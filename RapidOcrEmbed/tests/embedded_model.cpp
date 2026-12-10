#include "EmbeddedModel.h"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>

static std::vector<unsigned char> read(const std::filesystem::path& path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("Cannot open model file");
    return {std::istreambuf_iterator<char>(file), {}};
}

int wmain(int argc, wchar_t** argv) {
    try {
        if (argc != 3) throw std::runtime_error("Usage: embedded_model packed.bin original.model");
        bool rejected = false;
        try { decompressEmbeddedModel(nullptr, 8); }
        catch (const std::runtime_error&) { rejected = true; }
        if (!rejected) throw std::runtime_error("Null compressed model was accepted");

        const auto packed = read(argv[1]);
        std::vector<unsigned char> decoded;
        try { decoded = decompressEmbeddedModel(packed.data(), packed.size()); }
        catch (const std::runtime_error& e) {
            std::cerr << e.what() << '\n';
            return 2;
        }
        if (decoded != read(argv[2])) throw std::runtime_error("Decompressed model bytes differ");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
