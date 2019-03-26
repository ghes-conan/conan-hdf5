import os
import shutil
from conans import ConanFile, AutoToolsBuildEnvironment, tools
from conans.errors import ConanException


class ConfigurationException(Exception):
    pass


class Hdf5Conan(ConanFile):
    name = "hdf5"
    sha256 = "6d4ce8bf902a97b050f6f491f4268634e252a63dadd6656a1a9be5b7b7726fa8"

    version = "1.10.5"
    description = "HDF5 C and C++ libraries"
    license = "https://support.hdfgroup.org/ftp/HDF5/releases/COPYING"
    url = "https://github.com/ess-dmsc/conan-hdf5"
    settings = "os", "compiler", "build_type", "arch"
    requires = "zlib/1.2.11@conan/stable"
    options = {
        "cxx": [True, False],
        "shared": [True, False],
        "parallel": [True, False]
    }
    default_options = (
        "cxx=True",
        "shared=False",
        "parallel=False",
        "zlib:shared=False"
    )
    generators = "virtualbuildenv"

    folder_name = "hdf5-%s" % version
    archive_name = "%s.tar.gz" % folder_name

    def configure(self):
        if self.options.cxx and self.options.parallel:
            msg = "The cxx and parallel options are not compatible"
            raise ConfigurationException(msg)

    def source(self):
        tools.download(
            f"https://support.hdfgroup.org/ftp/HDF5/releases/hdf5-1.10/{self.folder_name}/src/{self.archive_name}",
            self.archive_name
        )
        tools.check_sha256(self.archive_name, self.sha256)
        tools.unzip(self.archive_name)
        os.unlink(self.archive_name)

    def build(self):
        configure_args = [
            "--prefix=",
            "--enable-hl",
            "--disable-sharedlib-rpath"
        ]

        if self.settings.build_type == "Debug":
            configure_args.append("--enable-build-mode=debug")

        if self.options.cxx:
            configure_args.append("--enable-cxx")

        if self.options.shared:
            configure_args.append("--enable-shared")
            configure_args.append("--disable-static")
        else:
            configure_args.append("--disable-shared")
            configure_args.append("--enable-static")

        if self.options.parallel:
            if os.environ.get("CC") is None:
                os.environ["CC"] = os.environ.get("MPICC", "mpicc")
            if os.environ.get("CXX") is None:
                os.environ["CXX"] = os.environ.get("MPICXX", "mpic++")
            configure_args.append("--enable-parallel")

        if tools.os_info.is_linux and self.options.shared:
            val = os.environ.get("LDFLAGS", "")
            os.environ["LDFLAGS"] = val + " -Wl,-rpath='$$ORIGIN/../lib'"

        os.mkdir("install")

        env_build = AutoToolsBuildEnvironment(self)
        env_build.configure(
            configure_dir=self.folder_name,
            args=configure_args
        )

        if tools.os_info.is_macos and self.options.shared:
            tools.replace_in_file(
                r"./libtool",
                r"-install_name \$rpath/\$soname",
                r"-install_name @rpath/\$soname"
            )

        env_build.make()

        cwd = os.getcwd()
        destdir = os.path.join(cwd, "install")
        env_build.make(args=["install", "DESTDIR="+destdir])

        # The paths in the HDF5 compiler wrapper are hard-coded, so
        # substitute the prefix by a variable named H5CC_PREFIX to be
        # passed to it. The compiler wrapper can be called h5cc or h5pcc.
        if self.options.parallel:
            hdf5_compiler_wrapper = os.path.join(destdir, "bin", "h5pcc")
        else:
            hdf5_compiler_wrapper = os.path.join(destdir, "bin", "h5cc")

        tools.replace_in_file(
            hdf5_compiler_wrapper,
            'prefix=""',
            'prefix="$(cd "$( dirname "$0" )" && pwd)/.."'
        )

        if tools.os_info.is_macos and self.options.shared:
            self._add_rpath_to_executables(os.path.join(destdir, "bin"))

        os.chdir(self.folder_name)
        os.rename("COPYING_LBNL_HDF5", "LICENSE.hdf5_LBNL")
        os.rename("COPYING", "LICENSE.hdf5")
        os.chdir(cwd)

    def _add_rpath_to_executables(self, path):
        executables = [
            "gif2h5", "h52gif", "h5clear", "h5copy", "h5debug", "h5diff",
            "h5dump", "h5format_convert", "h5import", "h5jam", "h5ls",
            "h5mkgrp", "h5perf_serial", "h5repack", "h5repart", "h5stat",
            "h5unjam", "h5watch"
        ]
        cwd = os.getcwd()
        os.chdir(path)
        for e in executables:
            cmd = "install_name_tool -add_rpath {0} {1}".format(
                "@executable_path/../lib", e
            )
            os.system(cmd)

        os.chdir(cwd)

    def package(self):
        self.copy("*", dst="bin", src="install/bin")
        self.copy("*", dst="include", src="install/include")
        self.copy("*", dst="lib", src="install/lib")
        if not tools.os_info.is_windows:
            self.copy("LICENSE.*", src=self.folder_name)
            self.copy("CHANGES.*", src=self.folder_name)

    def package_info(self):
        self.cpp_info.libs = ["hdf5", "hdf5_hl"]
        if self.options.cxx:
            self.cpp_info.libs.append("hdf5_cpp")
            self.cpp_info.libs.append("hdf5_hl_cpp")
