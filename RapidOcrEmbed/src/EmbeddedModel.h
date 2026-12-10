#pragma once
#include <cstddef>
#include <vector>

std::vector<unsigned char> decompressEmbeddedModel(const unsigned char* data, size_t size);
