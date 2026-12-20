ARQ_define_tools_exe(
    payload_regression
    LIBRARIES ARQCore ARQMarket
    DEV_ONLY
)

openssl_setup_runtime(payload_regression)

# The serialisers are loaded at runtime, so build them with the tool
add_dependencies(payload_regression ARQProtobuf ARQJson)

# Runs from the source tree: the payloads it checks are the checked-in ones under etc/payloads
add_test(NAME payload_regression_check
    COMMAND payload_regression --mode check
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(payload_regression_check PROPERTIES LABELS "payloads")
