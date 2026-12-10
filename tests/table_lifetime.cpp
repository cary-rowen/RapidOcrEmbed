#include "TableNet.h"
#include "OcrUtils.h"
#include <windows.h>
#include <tlhelp32.h>
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <iterator>
#include <memory>
#include <stdexcept>

static void require(bool condition, const char *message) {
    if (!condition)
        throw std::runtime_error(message);
}

static int threadCount() {
    std::unique_ptr<void, decltype(&CloseHandle)> snapshot(
        CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0), CloseHandle);
    require(snapshot.get() != INVALID_HANDLE_VALUE, "Cannot enumerate process threads");
    THREADENTRY32 entry{};
    entry.dwSize = sizeof(entry);
    require(Thread32First(snapshot.get(), &entry), "Cannot read process threads");
    int count = 0;
    do {
        if (entry.th32OwnerProcessID == GetCurrentProcessId())
            ++count;
    } while (Thread32Next(snapshot.get(), &entry));
    return count;
}

int main(int argc, char **argv) {
    try {
        require(argc == 4, "Usage: table_lifetime model.onnx dictionary.txt table.jpg");
        std::ifstream file(argv[1], std::ios::binary);
        std::vector<unsigned char> bytes{std::istreambuf_iterator<char>(file), {}};
        require(!bytes.empty(), "Missing table model");
        TableNet net;
        net.setNumThread(1);
        require(!net.isInitialized(), "A new table model must not be ready");
        const cv::Mat input(128, 256, CV_8UC3, cv::Scalar(255, 255, 255));
        bool uninitialized = false;
        try {
            net.recognize(input, 0, 1024);
        } catch (const std::logic_error &) {
            uninitialized = true;
        }
        require(uninitialized, "Uninitialized table inference must reject the call");
        bool rejected = false;
        const unsigned char invalid[] = {0, 1, 2, 3};
        try {
            net.initModel(invalid, sizeof(invalid));
        } catch (const std::exception &) {
            rejected = true;
        }
        require(rejected, "Invalid model was accepted before initialization");
        require(!net.isInitialized(), "A failed first load must not mark the model ready");
        const int initialThreads = threadCount();
        net.initModel(std::string(argv[1]));
        require(threadCount() == initialThreads,
                "Single-thread inference must not create worker threads");
        require(!net.isInitialized(), "A model without its dictionary must not be ready");
        rejected = false;
        try {
            net.recognize(input, 0, 1024);
        } catch (const std::logic_error &) {
            rejected = true;
        }
        require(rejected, "Table inference without a dictionary must reject the call");
        net.loadDict(argv[2]);
        require(net.isInitialized(), "A loaded table model must be ready");
        const auto expected = net.recognize(input, 0, 1024);
        require(!expected.htmlStructure.empty(), "Table inference returned no structure");
        auto check = [&] {
            require(net.isInitialized(), "Reload/failure discarded a usable table model");
            const auto actual = net.recognize(input, 0, 1024);
            require(actual.htmlStructure == expected.htmlStructure &&
                        actual.structureScore == expected.structureScore &&
                        actual.cellBoxes == expected.cellBoxes,
                    "Table session changed after reload/failure");
        };
        const unsigned char emptyDict[] = {'\n', '\r', '\n'};
        for (int failure = 0; failure < 3; ++failure) {
            rejected = false;
            try {
                if (failure == 0)
                    net.loadDict(std::string(argv[2]) + ".missing");
                else if (failure == 1)
                    net.loadDict(emptyDict, sizeof(emptyDict));
                else
                    net.loadDict(nullptr, 1);
            } catch (const std::exception &) {
                rejected = true;
            }
            require(rejected, "Invalid dictionary was accepted");
            check();
        }
        for (int i = 0; i < 3; ++i) {
            {
                std::vector<unsigned char> temporary(bytes.size() + 1);
                std::copy(bytes.begin(), bytes.end(), temporary.begin() + 1);
                net.initModel(temporary.data() + 1, bytes.size());
                std::fill(temporary.begin(), temporary.end(), 0xA5);
            }
            check(); // The caller's model buffer has already been destroyed.
            rejected = false;
            try {
                net.initModel(invalid, sizeof(invalid));
            } catch (const std::exception &) {
                rejected = true;
            }
            require(rejected, "Invalid in-memory model was accepted");
            check();
            rejected = false;
            try {
                net.initModel(nullptr, 16);
            } catch (const std::exception &) {
                rejected = true;
            }
            require(rejected, "Null model was accepted");
            check();
            rejected = false;
            try {
                net.initModel(invalid, 0);
            } catch (const std::exception &) {
                rejected = true;
            }
            require(rejected, "Zero-sized model was accepted");
            check();
            rejected = false;
            try {
                net.initModel(std::string(argv[1]) + ".missing");
            } catch (const std::exception &) {
                rejected = true;
            }
            require(rejected, "Missing file model was accepted");
            check();
            net.initModel(std::string(argv[1]));
            check();
        }
        TableNet parallel;
        parallel.setNumThread(2);
        const int serialThreads = threadCount();
        parallel.initModel(std::string(argv[1]));
        parallel.loadDict(argv[2]);
        require(threadCount() == serialThreads + 1,
                "Two inference threads must create exactly one additional worker");
        const cv::Mat table = readImageFile("", argv[3]);
        require(!table.empty(), "Missing table fixture");
        for (const auto &image : {input, table}) {
            const auto serialResult = net.recognize(image, 0, 1024);
            const auto parallelResult = parallel.recognize(image, 0, 1024);
            require(serialResult.htmlStructure == parallelResult.htmlStructure &&
                        serialResult.cellBoxes == parallelResult.cellBoxes &&
                        std::abs(serialResult.structureScore - parallelResult.structureScore) <
                            1e-5f,
                    "Thread count changed table recognition");
        }
        std::cout << "PASS: table lifetime, failed-load rollback and inference threads\n";
        return 0;
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
