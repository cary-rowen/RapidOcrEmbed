#include "CrnnNet.h"
#include "models/model_keys.h"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>

static void require(bool condition, const char *message) {
    if (!condition)
        throw std::runtime_error(message);
}

struct CrnnNetTest {
    static TextLine decode(CrnnNet &net, const std::vector<float> &values, size_t rows,
                           size_t columns) {
        return net.scoreToTextLine(values.data(), rows, columns);
    }

    static void checkCtc() {
        CrnnNet net;
        net.keys = {"blank", "A", "B", " "};
        const std::vector<int> ids{1, 1, 0, 1, 3, 3, 2, 0, 3};
        std::vector<float> values(ids.size() * 4, 0.0f);
        for (size_t i = 0; i < ids.size(); ++i)
            values[i * 4 + ids[i]] = 0.9f;
        const auto result = decode(net, values, ids.size(), 4);
        require(result.text == "AA B ", "CTC repeats, blank separation or final space was lost");
        require(result.charScores == std::vector<float>(5, 0.9f), "CTC character scores changed");
        const auto tie = decode(net, {0.0f, 0.8f, 0.8f, 0.0f}, 1, 4);
        require(tie.text == "A" && tie.charScores == std::vector<float>{0.8f},
                "Ties must select the first class");
        const auto blank = decode(net, {1.0f, 1.0f, 0.0f, 0.0f}, 1, 4);
        require(blank.text.empty() && blank.charScores.empty(),
                "Blank tie must not emit a character");
        require(decode(net, {}, 0, 4).text.empty(), "An empty sequence must produce no text");
        require(decode(net, {1.0f}, 1, 0).text.empty(), "An empty class axis must produce no text");
    }

    static void checkModel(const char *modelPath, const char *dictionaryPath) {
        std::ifstream file(modelPath, std::ios::binary);
        std::vector<unsigned char> model{std::istreambuf_iterator<char>(file), {}};
        require(!model.empty(), "Missing recognition model");
        CrnnNet fromFile, embedded, completeDictionary;
        fromFile.initModel(modelPath, dictionaryPath);
        embedded.initModel(model.data(), model.size(), keys_data, keys_data_size);
        std::string complete(reinterpret_cast<const char *>(keys_data), keys_data_size);
        complete += " \n";
        completeDictionary.initModel(model.data(), model.size(),
                                     reinterpret_cast<const unsigned char *>(complete.data()),
                                     complete.size());

        cv::Mat image(64, 640, CV_8UC3, cv::Scalar(255, 255, 255));
        cv::putText(image, "Hello world 123", {8, 44}, cv::FONT_HERSHEY_SIMPLEX, 1.3, {0, 0, 0}, 2);
        std::vector<cv::Mat> crops{image};
        const auto a = fromFile.getTextLines(crops, nullptr, nullptr);
        const auto b = embedded.getTextLines(crops, nullptr, nullptr);
        const auto shape = embedded.net->getSessionOutput(embedded.session, nullptr)->shape();
        require(shape.size() == 3 && shape[2] > 1, "Unexpected recognition output shape");
        require(embedded.keys.size() == static_cast<size_t>(shape[2]),
                "Embedded dictionary does not match model classes");
        require(fromFile.keys.size() == embedded.keys.size(),
                "File/embedded dictionary sizes differ");
        require(completeDictionary.keys == embedded.keys, "An existing space class was duplicated");
        require(embedded.keys.back() == " ", "Final class must decode as a space");
        require(
            std::equal(fromFile.keys.begin() + 1, fromFile.keys.end(), embedded.keys.begin() + 1),
            "File/embedded character indices differ");
        std::vector<float> values(2 * shape[2], 0.0f);
        values[shape[2] - 1] = values[shape[2]] = 1.0f;
        require(decode(embedded, values, 2, shape[2]).text == " ",
                "Model space class was discarded");

        require(a[0].text == b[0].text && a[0].charScores == b[0].charScores,
                "File/embedded inference results differ");
        require(b[0].text.find(' ') != std::string::npos, "Rendered words lost their spaces");
        std::cout << "PASS: " << shape[2] << " model classes; " << b[0].text << '\n';
    }
};

int main(int argc, char **argv) {
    try {
        require(argc == 3, "Usage: crnn_decode recognition.mnn dictionary.txt");
        CrnnNetTest::checkCtc();
        CrnnNetTest::checkModel(argv[1], argv[2]);
        return 0;
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
