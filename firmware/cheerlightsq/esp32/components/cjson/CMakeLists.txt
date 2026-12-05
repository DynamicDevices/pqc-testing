# SPDX-License-Identifier: MIT
if(NOT DEFINED ENV{CJSON_SOURCE_DIR})
    message(FATAL_ERROR "Set CJSON_SOURCE_DIR to the verified cJSON checkout")
endif()
idf_component_register(SRCS "$ENV{CJSON_SOURCE_DIR}/cJSON.c"
                       INCLUDE_DIRS "$ENV{CJSON_SOURCE_DIR}")
