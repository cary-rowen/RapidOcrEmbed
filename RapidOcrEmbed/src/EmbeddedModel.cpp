#include "EmbeddedModel.h"

#ifdef __EMBEDDED_MODELS__
#include <zlib.h>
#include <algorithm>
#include <array>
#include <climits>
#include <cstdint>
#include <cstring>
#include <stdexcept>

std::vector<unsigned char> decompressEmbeddedModel(const unsigned char* data, size_t size) {
    if (!data || size < 8 || size - 8 > ULONG_MAX || std::memcmp(data, "ROC1", 4))
        throw std::runtime_error("Invalid compressed model header");
    std::uint32_t originalSize;
    std::memcpy(&originalSize, data + 4, sizeof(originalSize));
    if (!originalSize || originalSize > INT_MAX)
        throw std::runtime_error("Invalid decompressed model size");

    std::vector<unsigned char> model(originalSize);
    uLongf decodedSize = originalSize;
    uLong encodedSize = static_cast<uLong>(size - 8);
    if (uncompress2(model.data(), &decodedSize, data + 8, &encodedSize) != Z_OK ||
        decodedSize != originalSize || encodedSize != size - 8)
        throw std::runtime_error("Model decompression failed");

    std::array<unsigned char, 65536> block;
    for (size_t offset = 0; offset < model.size(); offset += block.size()) {
        const auto count = (std::min)(block.size(), model.size() - offset);
        std::memcpy(block.data(), model.data() + offset, count);
        const auto words = count / 4;
        for (size_t byte = 0; byte < 4; ++byte)
            for (size_t word = 0; word < words; ++word)
                model[offset + word * 4 + byte] = block[byte * words + word];
    }
    return model;
}
#endif
