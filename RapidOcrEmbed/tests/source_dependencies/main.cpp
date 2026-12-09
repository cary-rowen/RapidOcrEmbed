#include <onnxruntime_cxx_api.h>

int main() {
    Ort::Env env(ORT_LOGGING_LEVEL_ERROR, "source-dependencies");
    Ort::SessionOptions options;
    return Ort::GetAvailableProviders().empty() ? 1 : 0;
}
