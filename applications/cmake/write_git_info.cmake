# Executado a cada build (cmake -P): grava o commit e o estado "sujo" da árvore em git_info.hpp,
# reescrevendo o arquivo apenas quando o conteúdo muda.
execute_process(COMMAND git -C ${SOURCE_DIR} rev-parse HEAD
                OUTPUT_VARIABLE commit OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET RESULT_VARIABLE rc)
if(NOT rc EQUAL 0)
  set(commit "unknown")
endif()
# Sujo: arquivos versionados alterados ou não versionados (um fonte novo também entra no build), exceto as
# saídas de experimentos e da análise; o mesmo critério do runner (common.git_state; DEC-026).
execute_process(COMMAND git -C ${SOURCE_DIR} status --porcelain --untracked-files=all -- .
                        ":(exclude)experiments-raw-output" ":(exclude)experiments-results"
                OUTPUT_VARIABLE status ERROR_QUIET)
if(status STREQUAL "")
  set(dirty 0)
else()
  set(dirty 1)
endif()
file(WRITE ${OUTPUT}.tmp "// Gerado por applications/cmake/write_git_info.cmake; não editar.\n#pragma once\n#define STENCIL_GIT_COMMIT \"${commit}\"\n#define STENCIL_GIT_DIRTY ${dirty}\n")
execute_process(COMMAND ${CMAKE_COMMAND} -E copy_if_different ${OUTPUT}.tmp ${OUTPUT})
file(REMOVE ${OUTPUT}.tmp)
