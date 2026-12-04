# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.16)
if(NOT DEFINED ENV{PQC_COMPONENT_DIR})
    message(FATAL_ERROR "Set PQC_COMPONENT_DIR to the verified esp-pqc checkout")
endif()
set(EXTRA_COMPONENT_DIRS "$ENV{PQC_COMPONENT_DIR}" "$ENV{PQC_COMPONENT_DIR}/components/mbedtls")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(cheerlightsq_client)
