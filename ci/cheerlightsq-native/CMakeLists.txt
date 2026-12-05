# SPDX-License-Identifier: MIT
# Native host interop only. No ESP-IDF toolchain or firmware cross-build.
cmake_minimum_required(VERSION 3.16)
project(cheerlightsq_native_interop C)
if(CMAKE_CROSSCOMPILING)
    message(FATAL_ERROR "This fixture is native-host only")
endif()
if(NOT CQ_TLS_SOURCE OR NOT CQ_OQS_SOURCE)
    message(FATAL_ERROR "Provide verified CQ_TLS_SOURCE and CQ_OQS_SOURCE directories")
endif()
set(OQS_BUILD_ONLY_LIB ON CACHE BOOL "" FORCE)
set(OQS_USE_OPENSSL OFF CACHE BOOL "" FORCE)
set(OQS_DIST_BUILD OFF CACHE BOOL "" FORCE)
set(OQS_MINIMAL_BUILD "KEM_ml_kem_768;SIG_ml_dsa_65" CACHE STRING "" FORCE)
set(ENABLE_PROGRAMS OFF CACHE BOOL "" FORCE)
set(ENABLE_TESTING OFF CACHE BOOL "" FORCE)
# Like the accepted IDF build, use the vendor's checked-in generated files;
# this flattened component does not ship upstream's generator framework.
set(GEN_FILES OFF CACHE BOOL "" FORCE)
set(USE_SHARED_MBEDTLS_LIBRARY OFF CACHE BOOL "" FORCE)
set(USE_STATIC_MBEDTLS_LIBRARY ON CACHE BOOL "" FORCE)
# TF-PSA builds independently of the TLS config. Enable the vendor PQC public
# key storage in every translation unit, not only those including TLS headers.
add_compile_definitions(MBEDTLS_SSL_TLS1_3_SIG_MLDSA65= MBEDTLS_X509_USE_C=)
add_subdirectory("${CQ_OQS_SOURCE}" oqs)
add_subdirectory("${CQ_TLS_SOURCE}" tls)
# The vendor assigns a pk_type enum constant to a sigalg enum. Their ML-DSA
# values are deliberately identical (asserted in main.c). Keep the diagnostic
# visible on the native compiler without changing the pinned vendor source.
target_compile_options(mbedtls PRIVATE -Wno-error=enum-conversion)
foreach(_target mbedtls mbedx509 tfpsacrypto builtin extras)
    if(TARGET ${_target})
        target_include_directories(${_target} PRIVATE
            "${CMAKE_CURRENT_BINARY_DIR}/oqs/include"
            "${CMAKE_CURRENT_LIST_DIR}/compat")
    endif()
endforeach()
add_executable(cheerlightsq-native main.c ../../firmware/cheerlightsq/protocol.c)
target_link_libraries(cheerlightsq-native PRIVATE mbedtls mbedx509 tfpsacrypto)
include("${CMAKE_CURRENT_LIST_DIR}/../../firmware/cheerlightsq/cmake/LinkPqcArchives.cmake")
cq_link_pqc_archives(cheerlightsq-native mbedtls tfpsacrypto oqs)
