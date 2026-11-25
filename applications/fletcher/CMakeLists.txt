cmake_minimum_required(VERSION 3.18)
project(fletcher_wave VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

# Set the architecture before enabling CUDA, which otherwise picks the compiler default.
if(NOT DEFINED CMAKE_CUDA_ARCHITECTURES)
    set(CMAKE_CUDA_ARCHITECTURES 89)
endif()
enable_language(CUDA)

find_package(CUDAToolkit REQUIRED)
find_package(Threads REQUIRED)
add_subdirectory(backends/cuda)

add_executable(fletcher_CUDA
    src/main.cpp
    src/model.cpp
    src/walltime.cpp
    src/source.cpp
    src/utils.cpp
    src/instrumented.cpp
    ../common/nvml_sampler.cpp
)
target_include_directories(fletcher_CUDA PRIVATE src include ../common)
if(STENCIL_GENERATED_DIR)
    target_include_directories(fletcher_CUDA PRIVATE ${STENCIL_GENERATED_DIR})
endif()
target_link_libraries(fletcher_CUDA PRIVATE cuda_backend CUDA::cudart Threads::Threads ${CMAKE_DL_LIBS})
