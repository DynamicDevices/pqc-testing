# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.16)
if(NOT DEFINED ENV{PQC_COMPONENT_DIR})
    message(FATAL_ERROR "Set PQC_COMPONENT_DIR to the verified esp-pqc checkout")
endif()
set(EXTRA_COMPONENT_DIRS "$ENV{PQC_COMPONENT_DIR}" "$ENV{PQC_COMPONENT_DIR}/components/mbedtls")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(cheerlightsq_client)

# The vendor override builds the bundled libraries but IDF6.0.3 also exports
# stock private/public header paths first. Do not mix the two ABIs. Preserve
# Espressif's port directories, mapping only paths inside the stock TLS tree.
set(_stock "$ENV{IDF_PATH}/components/mbedtls/mbedtls")
set(_bundled "$ENV{PQC_COMPONENT_DIR}/components/mbedtls/mbedtls")
idf_component_get_property(_wrapper mbedtls COMPONENT_LIB)
foreach(_target ${_wrapper} mbedtls mbedx509 tfpsacrypto builtin extras)
    if(TARGET ${_target})
        foreach(_property INCLUDE_DIRECTORIES INTERFACE_INCLUDE_DIRECTORIES)
            get_target_property(_dirs ${_target} ${_property})
            if(_dirs)
                string(REPLACE "${_stock}" "${_bundled}" _dirs "${_dirs}")
                set_property(TARGET ${_target} PROPERTY ${_property} "${_dirs}")
            endif()
        endforeach()
    endif()
endforeach()

# The bundled TLS and certificate-verification archives call liboqs directly.
# Express those dependencies on the actual library targets, not only on the
# esp-pqc wrapper, so the static linker places liboqs after its consumers.
foreach(_consumer mbedtls tfpsacrypto)
    if(NOT TARGET ${_consumer} OR NOT TARGET oqs)
        message(FATAL_ERROR "Required PQC library targets are missing")
    endif()
    target_link_libraries(${_consumer} PUBLIC oqs)
endforeach()
