cmake_minimum_required(VERSION 3.20.0)
project(pqc_host_fixture C)
include(${CMAKE_CURRENT_SOURCE_DIR}/../crypto.cmake)
add_executable(make_fixture make_fixture.c ${PQC_SOURCES} ${REF}/randombytes.c)
target_include_directories(make_fixture PRIVATE ${REF})
target_compile_definitions(make_fixture PRIVATE DILITHIUM_MODE=2)
target_compile_options(make_fixture PRIVATE -O2 -Wall -Wextra)
add_custom_command(OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/fixture.h
  COMMAND make_fixture ${CMAKE_CURRENT_BINARY_DIR}/fixture.h
  DEPENDS make_fixture VERBATIM)
add_custom_target(fixture ALL DEPENDS ${CMAKE_CURRENT_BINARY_DIR}/fixture.h)

add_executable(firmware_crypto firmware_crypto.c ${PQC_SOURCES} ${REF}/randombytes.c)
target_include_directories(firmware_crypto PRIVATE ${REF})
target_compile_definitions(firmware_crypto PRIVATE DILITHIUM_MODE=2)
target_compile_options(firmware_crypto PRIVATE -O2 -Wall -Wextra)
