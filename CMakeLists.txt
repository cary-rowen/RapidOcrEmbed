cmake_minimum_required(VERSION 3.24)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
project(RapidOcrOnnx)

set(OCR_OUTPUT "CLIB" CACHE STRING "Build the C API DLL")
if (NOT OCR_OUTPUT STREQUAL "CLIB")
    message(FATAL_ERROR "Only CLIB is supported; this repository has no CLI or JNI entry point")
endif ()

option(OCR_EMBEDDED_MODELS "embed models into DLL (single file distribution)" ON)
mark_as_advanced(OCR_EMBEDDED_MODELS)

if (NOT DEFINED OCR_ONNX)
    set(OCR_ONNX "CPU")
    message(STATUS "No OCR_ONNX, defaulting to CPU")
endif ()
if (NOT WIN32 OR NOT OCR_ONNX STREQUAL "CPU")
    message(FATAL_ERROR "The source dependency recipe supports Windows CPU builds only")
endif ()

set(CMAKE_CXX_STANDARD 17)
if (MSVC)
    add_compile_options(/utf-8 /W3)
endif ()
add_definitions(-DUNICODE -D_UNICODE)

set(OCR_DEPS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/build/source-deps/install" CACHE PATH "Source-built dependencies")
if (NOT EXISTS "${OCR_DEPS_DIR}/build-manifest.json")
    message(FATAL_ERROR "Run scripts/build_dependencies.py first; missing source-build manifest in ${OCR_DEPS_DIR}")
endif ()
list(PREPEND CMAKE_PREFIX_PATH "${OCR_DEPS_DIR}/onnxruntime" "${OCR_DEPS_DIR}/opencv")
set(MNN_DIR "${OCR_DEPS_DIR}/mnn")
set(MNN_LIB "${MNN_DIR}/lib/MNN.lib")
if (NOT EXISTS "${MNN_LIB}")
    message(FATAL_ERROR "Source-built MNN.lib not found: ${MNN_LIB}")
endif ()
add_compile_definitions(MNN_BUILD_STATIC_LIBS)
include_directories("${MNN_DIR}/include" "${OCR_DEPS_DIR}/onnxruntime/include/onnxruntime")
find_package(onnxruntime CONFIG REQUIRED)
set(OnnxRuntime_LIBS onnxruntime::onnxruntime)
set(OpenCV_STATIC ON)
find_package(OpenCV 4.6 CONFIG REQUIRED COMPONENTS core imgproc imgcodecs)
include_directories(${OpenCV_INCLUDE_DIRS})

# project include
include_directories(${CMAKE_CURRENT_SOURCE_DIR}/include)

# Embedded models support
if (OCR_EMBEDDED_MODELS)
    message(STATUS "Embedded models: ON")
    add_definitions(-D__EMBEDDED_MODELS__)
    include_directories(${CMAKE_CURRENT_SOURCE_DIR}/build/generated)
else ()
    message(STATUS "Embedded models: OFF")
endif ()

# source
file(GLOB OCR_SRC ${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp)
set(OCR_COMPILE_CODE ${OCR_SRC})

# img2table-cpp (bordered table detection, no model needed)
file(GLOB IMG2TABLE_SRC ${CMAKE_CURRENT_SOURCE_DIR}/third_party/img2table/src/table/*.cpp)
list(APPEND OCR_COMPILE_CODE ${IMG2TABLE_SRC})
include_directories(${CMAKE_CURRENT_SOURCE_DIR}/third_party/img2table/include)

# DLL and import library
add_library(RapidOcrOnnx SHARED ${OCR_COMPILE_CODE})
if (NOT DEFINED OCR_DLL_NAME)
    set(OCR_DLL_NAME "RapidOcrOnnx")
endif ()
set_target_properties(RapidOcrOnnx PROPERTIES OUTPUT_NAME "${OCR_DLL_NAME}")
target_compile_definitions(RapidOcrOnnx PRIVATE __CLIB__)
target_link_libraries(RapidOcrOnnx ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})

install(TARGETS RapidOcrOnnx RUNTIME DESTINATION bin ARCHIVE DESTINATION lib)
install(FILES include/OcrLiteCApi.h DESTINATION include)

if (OCR_EMBEDDED_MODELS)
    add_executable(table_lifetime EXCLUDE_FROM_ALL tests/table_lifetime.cpp
            src/TableNet.cpp src/OcrUtils.cpp src/clipper.cpp)
    target_link_libraries(table_lifetime ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})
    add_executable(crnn_decode EXCLUDE_FROM_ALL tests/crnn_decode.cpp
            src/CrnnNet.cpp src/OcrUtils.cpp src/clipper.cpp)
    target_link_libraries(crnn_decode ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})
endif ()
