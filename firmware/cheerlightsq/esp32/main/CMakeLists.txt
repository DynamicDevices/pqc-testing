# SPDX-License-Identifier: MIT
idf_component_register(
    SRCS "client.c" "../../protocol.c"
    INCLUDE_DIRS "../.."
    REQUIRES mbedtls esp-pqc esp_wifi esp_event esp_netif nvs_flash esp_timer
             esp_driver_uart cjson)
get_filename_component(_ca "${CMAKE_CURRENT_LIST_DIR}/../../../../site/cheerlights/lab-ca.pem" ABSOLUTE)
target_add_binary_data(${COMPONENT_LIB} "${_ca}" TEXT RENAME_TO lab_ca_pem)
