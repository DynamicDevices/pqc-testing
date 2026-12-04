# SPDX-License-Identifier: MIT
# The CI adapter links upstream to the independently pinned wolfSSL checkout.
COMPONENT_ADD_INCLUDEDIRS := include upstream
COMPONENT_SRCDIRS := upstream/src upstream/wolfcrypt/src
# The SDK's default discovery also selects every .S file, including x86/ARM
# implementations. This software-only Xtensa profile must use portable C only.
# Set objects explicitly so the SDK does not perform its default source scan.
COMPONENT_OBJS := $(patsubst $(COMPONENT_PATH)/%.c,%.o,$(foreach srcdir,$(COMPONENT_SRCDIRS),$(wildcard $(COMPONENT_PATH)/$(srcdir)/*.c)))
COMPONENT_OBJEXCLUDE := upstream/wolfcrypt/src/misc.o upstream/wolfcrypt/src/evp.o upstream/src/bio.o
CFLAGS += -DWOLFSSL_USER_SETTINGS
