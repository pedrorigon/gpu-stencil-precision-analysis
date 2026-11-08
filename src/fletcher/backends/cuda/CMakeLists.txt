add_library(cuda_backend STATIC
    cuda_driver.cpp
)

set_source_files_properties(cuda_driver.cpp PROPERTIES LANGUAGE CUDA)

target_include_directories(cuda_backend
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}
        ${CMAKE_SOURCE_DIR}/include
        ${CMAKE_SOURCE_DIR}
        ${CMAKE_SOURCE_DIR}/../common
)

target_compile_definitions(cuda_backend
    PUBLIC
        USE_CUDA
)

target_link_libraries(cuda_backend
    PUBLIC
        CUDA::cudart
)

target_compile_options(cuda_backend
    PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:-O3 --maxrregcount=127 -allow-unsupported-compiler>
)
