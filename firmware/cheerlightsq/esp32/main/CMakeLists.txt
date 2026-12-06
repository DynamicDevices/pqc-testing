# SPDX-License-Identifier: MIT
set(_drivers esp_driver_uart)
if(IDF_TARGET STREQUAL "esp32s2")
    list(APPEND _drivers esp_driver_rmt)
endif()
idf_component_register(
    SRCS "client.c" "../../protocol.c" "../../rgb.c"
    INCLUDE_DIRS "../.."
    REQUIRES mbedtls esp-pqc esp_wifi esp_event esp_netif nvs_flash esp_timer
             ${_drivers} cjson)
get_filename_component(_ca "${CMAKE_CURRENT_LIST_DIR}/../../../../site/cheerlights/lab-ca.pem" ABSOLUTE)
target_add_binary_data(${COMPONENT_LIB} "${_ca}" TEXT RENAME_TO lab_ca_pem)
