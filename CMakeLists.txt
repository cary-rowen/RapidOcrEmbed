cmake_minimum_required(VERSION 3.24)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
project(RapidOcrOnnx)

option(OCR_EMBEDDED_MODELS "embed models into DLL (single file distribution)" ON)
mark_as_advanced(OCR_EMBEDDED_MODELS)

if(NOT WIN32)
    message(FATAL_ERROR "The source dependency recipe supports Windows CPU builds only")
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(MSVC)
    add_compile_options(/utf-8 /W3)
endif()
add_compile_definitions(UNICODE _UNICODE)

set(OCR_DEPS_DIR
    "${CMAKE_CURRENT_SOURCE_DIR}/build/source-deps/install"
    CACHE PATH "Source-built dependencies")
if(NOT EXISTS "${OCR_DEPS_DIR}/build-manifest.json")
    message(
        FATAL_ERROR
            "Run scripts/build_dependencies.py first; missing source-build manifest in ${OCR_DEPS_DIR}"
    )
endif()
list(PREPEND CMAKE_PREFIX_PATH "${OCR_DEPS_DIR}/onnxruntime" "${OCR_DEPS_DIR}/opencv")
set(MNN_DIR "${OCR_DEPS_DIR}/mnn")
set(MNN_LIB "${MNN_DIR}/lib/MNN.lib")
if(NOT EXISTS "${MNN_LIB}")
    message(FATAL_ERROR "Source-built MNN.lib not found: ${MNN_LIB}")
endif()
add_compile_definitions(MNN_BUILD_STATIC_LIBS)
include_directories("${MNN_DIR}/include" "${OCR_DEPS_DIR}/onnxruntime/include/onnxruntime")
find_package(onnxruntime CONFIG REQUIRED)
set(OpenCV_STATIC ON)
find_package(OpenCV 4.6 CONFIG REQUIRED COMPONENTS core imgproc imgcodecs)
include_directories(${OpenCV_INCLUDE_DIRS})

include_directories(${CMAKE_CURRENT_SOURCE_DIR}/include)

# Embedded models support
if(OCR_EMBEDDED_MODELS)
    message(STATUS "Embedded models: ON")
    include_directories(${CMAKE_CURRENT_BINARY_DIR}/generated)
else()
    message(STATUS "Embedded models: OFF")
endif()

file(GLOB OCR_SRC CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp)

# img2table-cpp (bordered table detection, no model needed)
file(GLOB IMG2TABLE_SRC CONFIGURE_DEPENDS
     ${CMAKE_CURRENT_SOURCE_DIR}/third_party/img2table/src/table/*.cpp)
include_directories(${CMAKE_CURRENT_SOURCE_DIR}/third_party/img2table/include)

# DLL and import library
add_library(RapidOcrOnnx SHARED ${OCR_SRC} ${IMG2TABLE_SRC})
if(NOT DEFINED OCR_DLL_NAME)
    set(OCR_DLL_NAME "RapidOcrOnnx")
endif()
set_target_properties(RapidOcrOnnx PROPERTIES OUTPUT_NAME "${OCR_DLL_NAME}")
target_compile_definitions(RapidOcrOnnx PRIVATE __CLIB__)
target_link_libraries(RapidOcrOnnx PRIVATE ${MNN_LIB} onnxruntime::onnxruntime ${OpenCV_LIBS})

install(
    TARGETS RapidOcrOnnx
    RUNTIME DESTINATION bin
    ARCHIVE DESTINATION lib)
install(FILES include/OcrLiteCApi.h DESTINATION include)

if(OCR_EMBEDDED_MODELS)
    target_compile_definitions(RapidOcrOnnx PRIVATE __EMBEDDED_MODELS__)
    add_executable(api_consumer EXCLUDE_FROM_ALL tests/api_consumer.c)
    target_link_libraries(api_consumer PRIVATE RapidOcrOnnx)
    add_executable(table_lifetime EXCLUDE_FROM_ALL tests/table_lifetime.cpp src/TableNet.cpp
                                                   src/OcrUtils.cpp src/clipper.cpp)
    target_link_libraries(table_lifetime PRIVATE ${MNN_LIB} onnxruntime::onnxruntime ${OpenCV_LIBS})
    target_compile_definitions(table_lifetime PRIVATE __EMBEDDED_MODELS__)
    add_executable(crnn_decode EXCLUDE_FROM_ALL tests/crnn_decode.cpp src/CrnnNet.cpp
                                                src/OcrUtils.cpp src/clipper.cpp)
    target_link_libraries(crnn_decode PRIVATE ${MNN_LIB} onnxruntime::onnxruntime ${OpenCV_LIBS})
    target_compile_definitions(crnn_decode PRIVATE __EMBEDDED_MODELS__)
endif()
