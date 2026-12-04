# SPDX-License-Identifier: MIT
# Assisted-by: Briar
function(cq_link_pqc_archives executable tls crypto oqs)
    if(NOT TARGET ${executable})
        message(FATAL_ERROR "PQC executable target is missing")
    endif()
    get_target_property(_kind ${executable} TYPE)
    if(NOT _kind STREQUAL "EXECUTABLE")
        message(FATAL_ERROR "PQC archive grouping belongs only on an executable")
    endif()
    foreach(_archive ${tls} ${crypto} ${oqs})
        if(NOT TARGET ${_archive})
            message(FATAL_ERROR "Required PQC archive target is missing")
        endif()
        get_target_property(_kind ${_archive} TYPE)
        if(NOT _kind STREQUAL "STATIC_LIBRARY")
            message(FATAL_ERROR "Expected a static PQC archive")
        endif()
    endforeach()
    add_dependencies(${executable} ${tls} ${crypto} ${oqs})
    # Paths deliberately do not export TLS->oqs target usage dependencies.
    # GNU ld rescans this group to resolve references across these archives.
    # No unresolved-symbol suppression, whole-archive or weakened TLS setting.
    target_link_libraries(${executable} PRIVATE
        "-Wl,--start-group"
        "$<TARGET_FILE:${tls}>" "$<TARGET_FILE:${crypto}>" "$<TARGET_FILE:${oqs}>"
        "-Wl,--end-group")
endfunction()
