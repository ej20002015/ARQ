# Fails if proto/ has a wire-breaking change against master (or ARQ_PROTO_AGAINST, any git ref).
# Usage: cmake -DBUF_EXECUTABLE=<path to buf> -P proto/check_breaking.cmake (from the repository root). Run by the
# proto_breaking ctest (label "schema", `bld pb`) and directly by CI.

if(NOT BUF_EXECUTABLE OR NOT EXISTS "${BUF_EXECUTABLE}")
    message(FATAL_ERROR "buf not found at '${BUF_EXECUTABLE}'. Run 'bld c' to download it.")
endif()

set(against_ref "origin/master")
if(DEFINED ENV{ARQ_PROTO_AGAINST})
    set(against_ref "$ENV{ARQ_PROTO_AGAINST}")
endif()

# Compare with where this branch forked, so changes merged to master since don't show up as this branch's
execute_process(
    COMMAND git merge-base HEAD "${against_ref}"
    OUTPUT_VARIABLE base_commit
    OUTPUT_STRIP_TRAILING_WHITESPACE
    RESULT_VARIABLE git_result
)
if(NOT git_result EQUAL 0)
    message(FATAL_ERROR "Couldn't find the merge-base of HEAD and '${against_ref}'. Fetch it, or set ARQ_PROTO_AGAINST.")
endif()

message(STATUS "Checking proto/ for wire-breaking changes against ${against_ref} at ${base_commit}")
execute_process(
    COMMAND "${BUF_EXECUTABLE}" breaking proto --against ".git#ref=${base_commit},subdir=proto"
    RESULT_VARIABLE buf_result
)
if(NOT buf_result EQUAL 0)
    message(FATAL_ERROR "proto/ has wire-breaking changes (see above). See docs/design/schema-evolution.md#9-non-entity-messages.")
endif()
message(STATUS "No wire-breaking changes in proto/")
