cmake_minimum_required(VERSION 3.24)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
project(RapidOcrOnnx)

# Output BIN JNI CLIB
if (NOT DEFINED OCR_OUTPUT)
    set(OCR_OUTPUT "BIN")
    message(STATUS "No OCR_OUTPUT, defaulting to BIN")
endif ()
option(OCR_BENCHMARK "build benchmark" ON)
set(OCR_BENCHMARK ON)
#set(OCR_OUTPUT "BIN")

option(OCR_EMBEDDED_MODELS "embed models into DLL (single file distribution)" OFF)
mark_as_advanced(OCR_EMBEDDED_MODELS)

if (NOT DEFINED OCR_ONNX)
    set(OCR_ONNX "CPU")
    message(STATUS "No OCR_ONNX, defaulting to CPU")
endif ()
#set(OCR_OUTPUT "GPU")
if (NOT WIN32 OR NOT OCR_ONNX STREQUAL "CPU")
    message(FATAL_ERROR "The source dependency recipe supports Windows CPU builds only")
endif ()

set(CMAKE_CXX_STANDARD 17)
if (MSVC)
    add_compile_options(/utf-8 /W3)
endif ()
add_definitions(-DUNICODE -D_UNICODE)

set(OCR_DEPS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../build/source-deps/install" CACHE PATH "Source-built dependencies")
if (NOT EXISTS "${OCR_DEPS_DIR}/build-manifest.json")
    message(FATAL_ERROR "Run build_dependencies.py first; missing source-build manifest in ${OCR_DEPS_DIR}")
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
    include_directories(${CMAKE_CURRENT_SOURCE_DIR}/include/models)
    if (NOT EXISTS "${OCR_DEPS_DIR}/opencv/include/zlib/zlib.h")
        message(FATAL_ERROR "Rebuild source dependencies to install the zlib headers")
    endif ()
    include_directories(SYSTEM "${OCR_DEPS_DIR}/opencv/include/zlib")
    # Add table model embedding
    file(GLOB TABLE_MODEL_HEADERS ${CMAKE_CURRENT_SOURCE_DIR}/include/models/model_table*.h)
    if (TABLE_MODEL_HEADERS)
        message(STATUS "Table model headers found")
    endif ()
else ()
    message(STATUS "Embedded models: OFF")
endif ()

# source
file(GLOB OCR_SRC ${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp)
set(OCR_COMPILE_CODE ${OCR_SRC})

# img2table-cpp (bordered table detection, no model needed)
file(GLOB IMG2TABLE_SRC ${CMAKE_CURRENT_SOURCE_DIR}/img2table-cpp/src/table/*.cpp)
list(APPEND OCR_COMPILE_CODE ${IMG2TABLE_SRC})
include_directories(${CMAKE_CURRENT_SOURCE_DIR}/img2table-cpp/include)

# JNI
if (OCR_OUTPUT STREQUAL "JNI")
    find_package(JNI REQUIRED)
    if (JNI_FOUND)
        message("JNI FOUND")
        message(STATUS "JNI_LIBS: ${JNI_LIBS}")
        message(STATUS "JNI_INCLUDE_DIRS: ${JNI_INCLUDE_DIRS}")
        include_directories(${JNI_INCLUDE_DIRS})
    else ()
        message(FATAL_ERROR "JNI Not Found!")
    endif ()
endif ()

if (OCR_OUTPUT STREQUAL "JNI") # JNI
    add_library(RapidOcrOnnx SHARED ${OCR_COMPILE_CODE})
    target_compile_definitions(RapidOcrOnnx PRIVATE __JNI__)
    target_link_libraries(RapidOcrOnnx ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS} ${JNI_LIBS})
elseif (OCR_OUTPUT STREQUAL "CLIB") # CLIB (DLL + Static Lib)
    # 动态库 (DLL) — OUTPUT_NAME 与静态库统一为 RapidOcrOnnxStatic
    add_library(RapidOcrOnnx SHARED ${OCR_COMPILE_CODE})
    if (NOT DEFINED OCR_DLL_NAME)
        set(OCR_DLL_NAME "RapidOcrOnnxStatic")
    endif ()
    set_target_properties(RapidOcrOnnx PROPERTIES OUTPUT_NAME "${OCR_DLL_NAME}")
    # Keep the DLL import library separate from the Qt static library of the same name.
    set_target_properties(RapidOcrOnnx PROPERTIES ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/import")
    target_compile_definitions(RapidOcrOnnx PRIVATE __CLIB__)
    target_link_libraries(RapidOcrOnnx ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})

    # 静态库 (LIB)
    add_library(RapidOcrOnnxStatic STATIC ${OCR_COMPILE_CODE})
    target_compile_definitions(RapidOcrOnnxStatic PRIVATE __CLIB__)
    target_link_libraries(RapidOcrOnnxStatic ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})
elseif (OCR_OUTPUT STREQUAL "BIN") # BIN
    add_executable(RapidOcrOnnx ${OCR_COMPILE_CODE})
    target_compile_definitions(RapidOcrOnnx PRIVATE __EXEC__)
    target_link_libraries(RapidOcrOnnx ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})
endif ()

install(TARGETS RapidOcrOnnx EXPORT RapidOcrOnnx)
if (OCR_OUTPUT STREQUAL "CLIB") # CLIB
    # 安装静态库
    install(TARGETS RapidOcrOnnxStatic EXPORT RapidOcrOnnxStatic
            ARCHIVE DESTINATION lib)

    file(GLOB OCR_INCLUDE ${CMAKE_CURRENT_SOURCE_DIR}/include/*.h)
    install(FILES ${OCR_INCLUDE} DESTINATION include)

    if (OCR_EMBEDDED_MODELS)
        file(GLOB OCR_MODEL_INCLUDE ${CMAKE_CURRENT_SOURCE_DIR}/include/models/*.h)
        install(FILES ${OCR_MODEL_INCLUDE} DESTINATION include/models)
    endif ()
endif ()

if (OCR_ONNX STREQUAL "CUDA")
    target_compile_definitions(RapidOcrOnnx PRIVATE __CUDA__)
endif ()

# benchmark
if (OCR_BENCHMARK AND (OCR_OUTPUT STREQUAL "BIN"))
    add_executable(benchmark benchmark/benchmark.cpp
            src/EmbeddedModel.cpp
            src/clipper.cpp
            src/CrnnNet.cpp
            src/DbNet.cpp
            src/getopt.cpp
            src/OcrLite.cpp
            src/OcrUtils.cpp
            src/TbpuLayout.cpp)
    target_link_libraries(benchmark ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})
    target_compile_definitions(benchmark PRIVATE __EXEC__)

    if (OCR_ONNX STREQUAL "CUDA")
        target_compile_definitions(benchmark PRIVATE __CUDA__)
    endif ()
    install(TARGETS benchmark EXPORT benchmark
            ARCHIVE DESTINATION staticlib
            LIBRARY DESTINATION sharedlib
            RUNTIME DESTINATION bin)
endif ()

if (OCR_OUTPUT STREQUAL "CLIB" AND OCR_EMBEDDED_MODELS)
    add_executable(embedded_model EXCLUDE_FROM_ALL tests/embedded_model.cpp src/EmbeddedModel.cpp)
    target_include_directories(embedded_model PRIVATE src)
    target_link_libraries(embedded_model PRIVATE zlib)
    add_executable(table_lifetime EXCLUDE_FROM_ALL tests/table_lifetime.cpp
            src/TableNet.cpp src/OcrUtils.cpp src/clipper.cpp)
    target_link_libraries(table_lifetime ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})
    add_executable(crnn_decode EXCLUDE_FROM_ALL tests/crnn_decode.cpp
            src/CrnnNet.cpp src/OcrUtils.cpp src/clipper.cpp)
    target_link_libraries(crnn_decode ${MNN_LIB} ${OnnxRuntime_LIBS} ${OpenCV_LIBS})
endif ()
