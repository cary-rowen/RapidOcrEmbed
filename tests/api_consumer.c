#include "OcrLiteCApi.h"

int main(void) {
    OCR_HANDLE handle = OcrInitEmbedded(2);
    if (!handle) {
        return 1;
    }
    OcrDestroy(handle);
    return 0;
}
