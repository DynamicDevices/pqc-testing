set(REF ${CMAKE_CURRENT_LIST_DIR}/vendor/dilithium/ref)
set(PQC_SOURCES
  ${REF}/sign.c ${REF}/packing.c ${REF}/polyvec.c ${REF}/poly.c
  ${REF}/ntt.c ${REF}/reduce.c ${REF}/rounding.c
  ${REF}/fips202.c ${REF}/symmetric-shake.c)
