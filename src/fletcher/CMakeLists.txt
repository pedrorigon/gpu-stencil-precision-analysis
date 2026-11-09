cmake_minimum_required(VERSION 3.18)
project(fletcher_wave VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

if(NOT DEFINED BACKEND)
    message(FATAL_ERROR "BACKEND must be specified: -D BACKEND=[CUDA | HIP]")
endif()

if(NOT BACKEND MATCHES "^(CUDA|HIP)$")
    message(FATAL_ERROR "Unknown backend: ${BACKEND}. Valid values: CUDA, HIP")
endif()

set_property(CACHE BACKEND PROPERTY STRINGS CUDA HIP)

add_executable(fletcher_${BACKEND})

target_sources(fletcher_${BACKEND}
    PRIVATE
        src/main.cpp
        src/model.cpp
        src/walltime.cpp
        src/source.cpp
        src/utils.cpp
)

target_include_directories(fletcher_${BACKEND}
    PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/src
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/../common
)

# [ADAPTAÇÃO] Modo instrumentado do projeto (src/instrumented.cpp; usa o código comum em ../common). Só no
# backend CUDA; nos demais, as opções nomeadas são recusadas. STENCIL_GENERATED_DIR (passado pelo CMake do
# projeto) fornece o commit Git registrado em result.json.
if(BACKEND STREQUAL "CUDA")
    find_package(Threads REQUIRED)
    target_sources(fletcher_${BACKEND} PRIVATE
        src/instrumented.cpp
        ${CMAKE_CURRENT_SOURCE_DIR}/../common/nvml_sampler.cpp)
    target_include_directories(fletcher_${BACKEND} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../common)
    if(STENCIL_GENERATED_DIR)
        target_include_directories(fletcher_${BACKEND} PRIVATE ${STENCIL_GENERATED_DIR})
    endif()
    target_link_libraries(fletcher_${BACKEND} PRIVATE Threads::Threads ${CMAKE_DL_LIBS})
else()
    target_sources(fletcher_${BACKEND} PRIVATE src/instrumented_none.cpp)
endif()

if(BACKEND STREQUAL "CUDA")
    # Must be set before enable_language(CUDA), which otherwise fills in the
    # compiler's own default architecture.
    if(NOT DEFINED CMAKE_CUDA_ARCHITECTURES)
        set(CMAKE_CUDA_ARCHITECTURES 89)
    endif()

    enable_language(CUDA)

    find_package(CUDAToolkit REQUIRED)
    add_subdirectory(backends/cuda)

    target_link_libraries(fletcher_${BACKEND} PRIVATE cuda_backend CUDA::cudart)

elseif(BACKEND STREQUAL "HIP")
    enable_language(HIP)

    if(NOT CMAKE_HIP_ARCHITECTURES)
        set(CMAKE_HIP_ARCHITECTURES "native")
    endif()

    add_subdirectory(backends/hip)

    target_link_libraries(fletcher_${BACKEND} PRIVATE hip_backend)
endif()

message(STATUS "Configuring for backend: ${BACKEND}")
