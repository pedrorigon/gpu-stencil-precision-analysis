cmake_minimum_required(VERSION 3.18)

# A arquitetura CUDA é sempre explícita: applications/build.sh a deduz da GPU presente (nvidia-smi) ou
# recebe CUDA_ARCH; manualmente, -DCMAKE_CUDA_ARCHITECTURES=86 (ou lista "80;86;89;90").
if(NOT DEFINED CMAKE_CUDA_ARCHITECTURES)
  message(FATAL_ERROR "Defina CMAKE_CUDA_ARCHITECTURES (ex.: -DCMAKE_CUDA_ARCHITECTURES=86) ou use applications/build.sh")
endif()

project(gpu_stencil_precision LANGUAGES C CXX CUDA)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CUDA_STANDARD 17)
set(CMAKE_CUDA_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Tipo de build" FORCE)
endif()

find_package(CUDAToolkit REQUIRED)
find_package(Threads REQUIRED)

# Sem contração FMA no código de host: o GCC contrai a*b+c por padrão em aarch64 (ex.: nós Grace do
# PCAD), o que mudaria os coeficientes do modelo e a referência CPU entre plataformas.
add_compile_options($<$<COMPILE_LANGUAGE:CXX>:-ffp-contract=off>
                    $<$<COMPILE_LANGUAGE:CUDA>:-Xcompiler=-ffp-contract=off>)

# Metadados de build (configuração) e commit Git (recalculado a cada build).
set(GENERATED_DIR ${CMAKE_BINARY_DIR}/generated)
string(TOUPPER "${CMAKE_BUILD_TYPE}" _bt)
set(STENCIL_CUDA_FLAGS_STR "${CMAKE_CUDA_FLAGS} ${CMAKE_CUDA_FLAGS_${_bt}}")
configure_file(applications/cmake/build_info.hpp.in ${GENERATED_DIR}/build_info.hpp @ONLY)
add_custom_target(git_info ALL
  COMMAND ${CMAKE_COMMAND} -DSOURCE_DIR=${CMAKE_SOURCE_DIR} -DOUTPUT=${GENERATED_DIR}/git_info.hpp
          -P ${CMAKE_SOURCE_DIR}/applications/cmake/write_git_info.cmake
  BYPRODUCTS ${GENERATED_DIR}/git_info.hpp
  COMMENT "Registrando commit Git do código-fonte")

# ---- Código comum ----
add_library(stencil_common STATIC applications/common/nvml_sampler.cpp)
target_include_directories(stencil_common PUBLIC applications/common ${GENERATED_DIR} ${CUDAToolkit_INCLUDE_DIRS})
target_link_libraries(stencil_common PUBLIC CUDA::cudart Threads::Threads ${CMAKE_DL_LIBS})

add_executable(stencil_compare applications/common/stencil_compare.cpp)
target_include_directories(stencil_compare PRIVATE applications/common)

# Formatos de 8 e 16 bits: biblioteca do host x conversões do CUDA na GPU (teste autoverificável).
add_executable(minifloat_check tests/numerical/minifloat_check.cu)
target_include_directories(minifloat_check PRIVATE applications/common applications/hotspot3d)
add_executable(precision_contract_check tests/numerical/precision_contract_check.cpp)
target_include_directories(precision_contract_check PRIVATE applications/common)
# Formato (E, M) escolhido na execução (A1 e C2): igual aos templates e ao oráculo independente, no host.
add_executable(runtime_format_check tests/numerical/runtime_format_check.cpp)
target_include_directories(runtime_format_check PRIVATE applications/common)
# O mesmo codec x conversões de host do CUDA (FP16 e BF16 em todos os floats, FP8 por amostragem e bordas).
add_executable(runtime_format_cuda_check tests/numerical/runtime_format_cuda_check.cu)
target_include_directories(runtime_format_cuda_check PRIVATE applications/common)
add_executable(fixed_point_check tests/numerical/fixed_point_check.cpp)
target_include_directories(fixed_point_check PRIVATE applications/common)
add_executable(fletcher_model_check tests/numerical/fletcher_model_check.cpp)
add_executable(moment_division_check tests/numerical/moment_division_check.cpp)  # DEC-048, versão 6 do tc16
add_executable(repetitions_check tests/numerical/repetitions_check.cpp)
target_include_directories(repetitions_check PRIVATE applications/common)
add_executable(hotspot_increment_check tests/numerical/hotspot_increment_check.cpp)
target_include_directories(hotspot_increment_check PRIVATE applications/common applications/hotspot3d)
target_include_directories(moment_division_check PRIVATE applications/common)
target_compile_options(moment_division_check PRIVATE -ffp-contract=off)
add_executable(integer_rounding_check tests/numerical/integer_rounding_check.cpp)  # DEC-048, versão 5 do tci8fp64
target_include_directories(integer_rounding_check PRIVATE applications/common)
target_compile_options(integer_rounding_check PRIVATE -ffp-contract=off)
target_include_directories(fletcher_model_check PRIVATE applications/common applications/fletcher/include)
add_executable(tensor_mma_check tests/numerical/tensor_mma_check.cu)
target_include_directories(tensor_mma_check PRIVATE applications/common)
add_executable(tensor_scale_check tests/numerical/tensor_scale_check.cu)
target_include_directories(tensor_scale_check PRIVATE applications/common)
add_executable(integer_tensor_check tests/numerical/integer_tensor_check.cu)
target_include_directories(integer_tensor_check PRIVATE applications/common)
add_executable(hotspot_tensor_check tests/numerical/hotspot_tensor_check.cu)
target_include_directories(hotspot_tensor_check PRIVATE applications/common applications/hotspot3d)
# [Etapa 3] Aritméticas emuladas (formatos (E, M) corretamente arredondados, posit16, palavra dupla) e TF32 no host.
add_executable(rounded_arith_check tests/numerical/rounded_arith_check.cu)
target_include_directories(rounded_arith_check PRIVATE applications/common)

# ---- HotSpot3D adaptado ----
# hotspot3d: build de produção (contração FMA padrão do nvcc).
# hotspot3d_nofma: -fmad=false, usado somente nos testes de igualdade bit a bit com a referência CPU.
function(add_hotspot3d name fmad)
  add_executable(${name} applications/hotspot3d/hotspot3d_main.cu applications/hotspot3d/hotspot3d_cpu.cpp)
  target_include_directories(${name} PRIVATE applications/hotspot3d)
  target_link_libraries(${name} PRIVATE stencil_common)
  target_compile_definitions(${name} PRIVATE STENCIL_FMAD=${fmad})
  if(NOT fmad)
    target_compile_options(${name} PRIVATE $<$<COMPILE_LANGUAGE:CUDA>:-fmad=false>)
  endif()
  add_dependencies(${name} git_info)
endfunction()
add_hotspot3d(hotspot3d 1)
add_hotspot3d(hotspot3d_nofma 0)

# ---- HotSpot3D original (Rodinia 3.1, intocado) para baseline e regressão ----
set(RODINIA_HS3D ${CMAKE_SOURCE_DIR}/applications/third_party/rodinia_3.1/cuda/hotspot3D)
# Flags exatamente como no Makefile original (FLAGS = -g -G, sem -arch); o include de
# ~/rodinia_3.0/common/make.config do Makefile não é portável, por isso o comando é explícito.
add_custom_command(OUTPUT ${CMAKE_BINARY_DIR}/rodinia_hotspot3d_makefile_flags
  COMMAND ${CMAKE_CUDA_COMPILER} -g -G ${RODINIA_HS3D}/3D.cu -o ${CMAKE_BINARY_DIR}/rodinia_hotspot3d_makefile_flags
  DEPENDS ${RODINIA_HS3D}/3D.cu ${RODINIA_HS3D}/opt1.cu
  COMMENT "Rodinia HotSpot3D original com as flags do Makefile (-g -G)")
add_custom_target(rodinia_hotspot3d_makefile_flags_target ALL
  DEPENDS ${CMAKE_BINARY_DIR}/rodinia_hotspot3d_makefile_flags)
# Mesmo código-fonte, compilado otimizado para as arquiteturas do projeto.
add_executable(rodinia_hotspot3d_opt ${RODINIA_HS3D}/3D.cu)
# Harness: inclui 3D.cu/opt1.cu sem modificação e grava em binário os estados GPU e CPU do original.
add_executable(rodinia_hotspot3d_harness tests/regression/rodinia_harness.cu)
target_include_directories(rodinia_hotspot3d_harness PRIVATE ${RODINIA_HS3D})

# ---- Fletcher (fletcher-default) ----
# Construído pelo CMakeLists do próprio Fletcher: applications/fletcher/ é a cópia adaptada (políticas de precisão e
# modo instrumentado; DEC-019) e a intocada de applications/third_party/ é a referência de regressão da política Fp32.
# Todas recebem as arquiteturas do projeto e o host sem contração FMA (o modelo de model_setup.hpp e Source()
# são calculados no host em float). Uma política de precisão por binário (FLETCHER_PRECISION, precision.hpp).
include(ExternalProject)
function(add_fletcher name source_dir)  # ARGN: definições extras de compilação; NO_FMAD: -fmad=false no dispositivo
  set(defs "")
  set(register_limit 127)
  if(name MATCHES "^fletcher_(tc|dp4a|bfp)")
    set(register_limit 255)
  endif()
  set(cuda_extra "")
  foreach(d ${ARGN})
    if(d STREQUAL "NO_FMAD")
      string(APPEND cuda_extra " -fmad=false")
      string(APPEND defs " -DSTENCIL_FMAD=0")
    else()
      string(APPEND defs " -D${d}")
    endif()
  endforeach()
  set(backend_args)
  if(name STREQUAL "fletcher_pristine")
    list(APPEND backend_args CMAKE_ARGS -DBACKEND=CUDA)
  endif()
  ExternalProject_Add(${name}
    SOURCE_DIR ${source_dir}
    BINARY_DIR ${CMAKE_BINARY_DIR}/${name}
    ${backend_args}
    CMAKE_CACHE_ARGS
      -DCMAKE_BUILD_TYPE:STRING=${CMAKE_BUILD_TYPE}
      -DCMAKE_CXX_COMPILER:FILEPATH=${CMAKE_CXX_COMPILER}
      -DCMAKE_CUDA_COMPILER:FILEPATH=${CMAKE_CUDA_COMPILER}
      -DCMAKE_CUDA_ARCHITECTURES:STRING=${CMAKE_CUDA_ARCHITECTURES}
      -DCMAKE_CXX_FLAGS:STRING=-ffp-contract=off${defs}
      -DCMAKE_CUDA_FLAGS:STRING=-Xcompiler=-ffp-contract=off${defs}${cuda_extra}
      -DSTENCIL_GENERATED_DIR:PATH=${GENERATED_DIR}
      -DSTENCIL_MAX_REGISTERS:STRING=${register_limit}
    DEPENDS git_info
    INSTALL_COMMAND ""
    BUILD_ALWAYS ON)
endfunction()
add_fletcher(fletcher ${CMAKE_SOURCE_DIR}/applications/fletcher)  # Fp32: controle, idêntico ao intocado
add_fletcher(fletcher_fp64 ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Fp64)
add_fletcher(fletcher_fp16s ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Fp16s)
add_fletcher(fletcher_bf16s ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Bf16s)
add_fletcher(fletcher_bf16 ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Bf16)
# Estendidas (DEC-028).
foreach(policy Fp8e4m3s Fp8e5m2s Fp32mbf16 Fp16smbf16 Bf16smbf16 Fp16ssr Bf16ssr
        Fp8e4m3z Fp8e4m3zsr Fp8e5m2z Fp8e5m2zsr Fp7e3m3z Fp7e3m3zsr Fp6e2m3z Fp6e2m3zsr Fp6e3m2z Fp6e3m2zsr
        Fp5e2m2z Fp5e2m2zsr Fp5e3m1z Fp5e3m1zsr Fp4e2m1z Fp4e2m1zsr
        Q32 Q16 Q16sr Q12sr Q8 Q8sr Q6sr Q5sr Q4sr)
  string(TOLOWER ${policy} policy_id)
  add_fletcher(fletcher_${policy_id} ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=${policy})
endforeach()
# [A1, C2] Formatos lógicos (E, M) escolhidos na execução: Exmy com as opções de compilação do Fp32 (e de fp16s, bf16s
# e fp16ssr, que reproduz), Exmynd com as do Fp32nd.
add_fletcher(fletcher_exmy ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Exmy)
add_fletcher(fletcher_exmynd ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Exmynd NO_FMAD)
# [C1] Leapfrog incremental: Exmyi com as opções de compilação do Exmy, Fp64i com as do Fp64 (equivalência com o original).
add_fletcher(fletcher_exmyi ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Exmyi)
add_fletcher(fletcher_fp64i ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Fp64i)
# Aritmética de pares só é válida sem contração de FMA (lowbit_field.hpp; DEC-028).
add_fletcher(fletcher_dw32 ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Dw32 NO_FMAD)
foreach(policy Fp32diff Fp64diff Bf16diff Fp32nd I16q12 I32q24 I16q12sr Emue4m3 Emue5m2 Emufp6 Emufp4)
  string(TOLOWER ${policy} policy_id)
  add_fletcher(fletcher_${policy_id} ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=${policy} NO_FMAD)
endforeach()
foreach(policy Fp16nd Fp16ndsr Bf16nd)
  string(TOLOWER ${policy} policy_id)
  add_fletcher(fletcher_${policy_id} ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=${policy} FLETCHER_NATIVE_SIMD=1 NO_FMAD)
endforeach()
# [Etapa 3] Aritmética emulada corretamente arredondada (E, M) e posit(16,1); estado FP32 com tendência em 16 bits;
# TF32, 3×TF32, BF16×3 e BF16×6 nos Tensor Cores.
foreach(policy Emue5m10 Emue8m7 Emue6m9 Emue8m10 Emue8m13 Emue8m16 Emue8m19 Emup16)
  string(TOLOWER ${policy} policy_id)
  add_fletcher(fletcher_${policy_id} ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=${policy} NO_FMAD)
endforeach()
foreach(policy Fp16t32 Bf16t32 Fp16ndk)
  string(TOLOWER ${policy} policy_id)
  add_fletcher(fletcher_${policy_id} ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=${policy} FLETCHER_NATIVE_SIMD=1 NO_FMAD)
endforeach()
foreach(policy Tctf32 Tctf32x3 Tcbf16x3 Tcbf16x6 Tc16h Tcs16 Tcsbf16)
  string(TOLOWER ${policy} policy_id)
  add_fletcher(fletcher_${policy_id} ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=${policy} NO_FMAD)
endforeach()
add_fletcher(fletcher_pristine ${CMAKE_SOURCE_DIR}/applications/third_party/fletcher-mixed-precision/fletcher-default)
add_fletcher(fletcher_bf16legacy ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=Bf16legacy)
foreach(policy Tc16 Tcbf16 Tce4m3 Tce5m2 Tc32control Tcbf16x9 Tci8fp64 Tci8crt Dp4afp64 Bfp16tc16 Bfp8tc16 Bfp8tce4m3 Tc16v2 Tci8fp64v2 Tc16v3 Tc16v4 Tc16v5 Tc16v6 Tci8fp64v3 Tc16v7 Tc16v8 Tc16v9 Tc16v10 Tci8fp64v4 Tci8fp64v5)
  string(TOLOWER ${policy} policy_id)
  add_fletcher(fletcher_${policy_id} ${CMAKE_SOURCE_DIR}/applications/fletcher FLETCHER_PRECISION=${policy} NO_FMAD)
endforeach()

# ---- Testes ----
enable_testing()
find_package(Python3 REQUIRED COMPONENTS Interpreter)
foreach(t
    tests/correctness/test_hotspot3d_cpu_bitwise.py
    tests/correctness/test_hotspot3d_analytic.py
    tests/correctness/test_hotspot3d_modes.py
    tests/correctness/test_hotspot3d_extended.py
    tests/correctness/test_hotspot3d_increment.py
    tests/correctness/test_fletcher_extended.py
    tests/correctness/test_hotspot3d_sanitizer.py
    tests/numerical/test_stencil_compare.py
    tests/numerical/test_kernel_profile_parse.py
    tests/regression/test_rodinia_buffer_swap.py
    tests/regression/test_fletcher_fp32_pristine.py
    tests/correctness/test_fletcher_physics.py
    tests/correctness/test_precision_v2.py
    tests/correctness/test_logical_formats.py
    tests/correctness/test_incremental_leapfrog.py
    tests/correctness/test_update_gap.py
    tests/correctness/test_precision_v2_sanitizer.py
    tests/correctness/test_precision_v2_isa.py
    tests/correctness/test_fletcher_modes.py
    tests/correctness/test_fletcher_sanitizer.py
    tests/correctness/test_repetitions_and_samples.py
    tests/correctness/test_etapa3_strategies.py)
  get_filename_component(_n ${t} NAME_WE)
  add_test(NAME ${_n} COMMAND ${Python3_EXECUTABLE} ${CMAKE_SOURCE_DIR}/${t} --build-dir ${CMAKE_BINARY_DIR})
  set_tests_properties(${_n} PROPERTIES SKIP_RETURN_CODE 77 ENVIRONMENT "CUDA_BIN_DIR=${CUDAToolkit_BIN_DIR}")
endforeach()
add_test(NAME third_party_pristine COMMAND ${CMAKE_SOURCE_DIR}/applications/third_party/verify_sources.sh)
add_test(NAME test_minifloat COMMAND minifloat_check)
add_test(NAME test_precision_contract COMMAND precision_contract_check)
add_test(NAME test_runtime_format COMMAND runtime_format_check)
add_test(NAME test_runtime_format_cuda COMMAND runtime_format_cuda_check)
add_test(NAME test_fixed_point COMMAND fixed_point_check)
add_test(NAME test_fletcher_model COMMAND fletcher_model_check)
add_test(NAME test_repetitions COMMAND repetitions_check)
add_test(NAME test_hotspot_increment COMMAND hotspot_increment_check)
add_test(NAME test_precision_v2_moment_division COMMAND moment_division_check)
add_test(NAME test_precision_v2_integer_rounding COMMAND integer_rounding_check)
add_test(NAME test_tensor_mma COMMAND tensor_mma_check)
set_tests_properties(test_tensor_mma PROPERTIES SKIP_RETURN_CODE 77)
add_test(NAME test_tensor_scale COMMAND tensor_scale_check)
set_tests_properties(test_tensor_scale PROPERTIES SKIP_RETURN_CODE 77)
add_test(NAME test_integer_tensor COMMAND integer_tensor_check)
set_tests_properties(test_integer_tensor PROPERTIES SKIP_RETURN_CODE 77)
add_test(NAME test_rounded_arith COMMAND rounded_arith_check)
add_test(NAME test_hotspot_tensor COMMAND hotspot_tensor_check)
set_tests_properties(test_hotspot_tensor PROPERTIES SKIP_RETURN_CODE 77)
