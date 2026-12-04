# SPDX-License-Identifier: MIT
# The CI adapter links upstream to the independently pinned wolfSSL checkout.
COMPONENT_ADD_INCLUDEDIRS := include upstream
COMPONENT_SRCDIRS := upstream/src upstream/wolfcrypt/src
COMPONENT_OBJEXCLUDE := upstream/wolfcrypt/src/misc.o upstream/wolfcrypt/src/evp.o upstream/src/bio.o
CFLAGS += -DWOLFSSL_USER_SETTINGS
