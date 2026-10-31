add_library(hip_backend STATIC
    hip_driver.cpp
)

set_source_files_properties(hip_driver.cpp PROPERTIES LANGUAGE HIP)

target_include_directories(hip_backend
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}
        ${CMAKE_SOURCE_DIR}/include
        ${CMAKE_SOURCE_DIR}
)

target_compile_definitions(hip_backend
    PUBLIC
        USE_HIP
)

target_compile_options(hip_backend
    PRIVATE $<$<COMPILE_LANGUAGE:HIP>:-O3>
)
