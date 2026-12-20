file(GLOB_RECURSE PROTO_FILES "*.proto")

set(PROTO_BINARY_DIR "${CMAKE_CURRENT_BINARY_DIR}/proto_gen/proto_gen")
file(MAKE_DIRECTORY ${PROTO_BINARY_DIR})
set(PROTO_IMPORT_DIRS ".")

get_target_property(PROTOC_EXE_PATH gRPC::protoc IMPORTED_LOCATION)
message(STATUS "Protoc exe path: ${PROTOC_EXE_PATH}")

# Generate protobuf C++ sources
protobuf_generate(
    LANGUAGE cpp
    OUT_VAR PROTO_SRCS
    PROTOC_OUT_DIR "${PROTO_BINARY_DIR}"
    IMPORT_DIRS ${PROTO_IMPORT_DIRS}
    PROTOS ${PROTO_FILES}
    PROTOC_EXE ${PROTOC_EXE_PATH})

# Generate gRPC C++ sources
protobuf_generate(
    LANGUAGE grpc
    GENERATE_EXTENSIONS .grpc.pb.h .grpc.pb.cc
    OUT_VAR GRPC_SRCS
    PROTOC_OUT_DIR "${PROTO_BINARY_DIR}"
    IMPORT_DIRS ${PROTO_IMPORT_DIRS}
    PLUGIN "protoc-gen-grpc=$<TARGET_FILE:gRPC::grpc_cpp_plugin>"
    PROTOS ${PROTO_FILES}
    PROTOC_EXE ${PROTOC_EXE_PATH})

# Bundle everything into one static library
add_library(proto-lib STATIC
    ${PROTO_SRCS}
    ${GRPC_SRCS})

set_target_properties(proto-lib PROPERTIES FOLDER "custom_targets")

# Consumers just need this include path
target_include_directories(proto-lib PUBLIC
    "$<BUILD_INTERFACE:${CMAKE_CURRENT_BINARY_DIR}/proto_gen>")

# Hide Protobuf/gRPC dependencies inside proto-lib
target_link_libraries(proto-lib
    PUBLIC
    grpc_interface
)

set_target_properties(proto-lib PROPERTIES POSITION_INDEPENDENT_CODE ON)

set(PROTO_GRPC_LINK_LIB "proto-lib" PARENT_SCOPE)

# Wire-breaking changes against master, with buf. Labelled "schema" so ordinary test runs skip it; run with `bld pb`.
add_test(NAME proto_breaking
    COMMAND ${CMAKE_COMMAND} -DBUF_EXECUTABLE=${BUF_EXECUTABLE} -P "${CMAKE_CURRENT_SOURCE_DIR}/check_breaking.cmake"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(proto_breaking PROPERTIES LABELS "schema")