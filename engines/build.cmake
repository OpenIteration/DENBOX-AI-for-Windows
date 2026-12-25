# Read by CMake after each project() of llama.cpp, see build.py. MinGW would put "lib" before the names of the libraries. They keep the
# names that they have on Windows, so that the lists of files are the same whatever compiler made them.
set(CMAKE_SHARED_LIBRARY_PREFIX "")
set(CMAKE_SHARED_MODULE_PREFIX "")
