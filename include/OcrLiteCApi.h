#ifndef __OCR_LITE_C_API_H__
#define __OCR_LITE_C_API_H__

#ifdef __cplusplus
extern "C" {
#endif

#ifdef _WIN32
#ifdef __CLIB__
#define _QM_OCR_API __declspec(dllexport)
#else
#define _QM_OCR_API __declspec(dllimport)
#endif
#else
#define _QM_OCR_API
#endif

typedef void *OCR_HANDLE;
typedef char OCR_BOOL;

#ifndef NULL
#define NULL 0
#endif
#ifndef TRUE
#define TRUE 1
#endif
#ifndef FALSE
#define FALSE 0
#endif

typedef struct __ocr_param {
    int padding;
    int maxSideLen;
    float boxScoreThresh;
    float boxThresh;
    float unClipRatio;
    int doAngle; // 1 means do
} OCR_PARAM;

/*
Use a positive nThreads to set CPU inference threads for both OCR and SLANet.
This is a per-engine setting, not a limit on all threads in the process.
*/
// Initialization fails if a required model/dictionary cannot be loaded or the dictionary is empty.
_QM_OCR_API OCR_HANDLE OcrInit(const char *szDetModel, const char *szClsModel,
                               const char *szRecModel, const char *szKeyPath, int nThreads);

_QM_OCR_API OCR_HANDLE OcrInitEmbedded(int nThreads);

// Detection accepts NULL pParam: OCR defaults to doAngle=1, tables to doAngle=0.
// Each detection resets its own results (OCR text/blocks or table results).
// Bad images and caught inference exceptions return FALSE/0 with those results empty.
_QM_OCR_API OCR_BOOL OcrDetect(OCR_HANDLE handle, const char *imgPath, const char *imgName,
                               OCR_PARAM *pParam);

_QM_OCR_API OCR_BOOL OcrDetectMem(OCR_HANDLE handle, const unsigned char *imgData, int imgSize,
                                  OCR_PARAM *pParam);

_QM_OCR_API int OcrGetLen(OCR_HANDLE handle);

// Text getters return the UTF-8 byte count without the NUL terminator.
// NULL buffers query the length. Nonpositive or insufficient capacities write nothing.
// A complete copy requires capacity > byte count, including for empty results.
_QM_OCR_API int OcrGetResult(OCR_HANDLE handle, char *szBuf, int nLen);

_QM_OCR_API int OcrGetResultMem(OCR_HANDLE handle, char **szBuf);

// Release a buffer from either *ResultMem API, including empty results. NULL is safe.
// Buffers remain caller-owned after OcrDestroy; free them before unloading this DLL.
_QM_OCR_API void OcrFreeResult(void *buffer);

_QM_OCR_API void OcrDestroy(OCR_HANDLE handle);

_QM_OCR_API int OcrDetectEx(OCR_HANDLE handle, const char *imgPath, const char *imgName,
                            OCR_PARAM *pParam);

_QM_OCR_API int OcrDetectMemEx(OCR_HANDLE handle, const unsigned char *imgData, int imgSize,
                               OCR_PARAM *pParam);

_QM_OCR_API int OcrGetBlockCount(OCR_HANDLE handle);

_QM_OCR_API int OcrGetBlockText(OCR_HANDLE handle, int index, char *szBuf, int nLen);

_QM_OCR_API float OcrGetBlockScore(OCR_HANDLE handle, int index);

// Writes eight coordinates; a NULL buffer returns 0.
_QM_OCR_API int OcrGetBlockBox(OCR_HANDLE handle, int index, int *szBuf);

// Returns the number copied; a NULL buffer or nonpositive capacity returns 0.
_QM_OCR_API int OcrGetBlockCharScores(OCR_HANDLE handle, int index, float *szBuf, int nLen);

_QM_OCR_API int OcrGetBlockAngle(OCR_HANDLE handle, int index);

_QM_OCR_API float OcrGetBlockAngleScore(OCR_HANDLE handle, int index);

// Applies to the next completed OCR pass (including OCR within table recognition), then resets.
_QM_OCR_API void OcrSetLayoutStrategy(OCR_HANDLE handle, const char *szStrategy);

_QM_OCR_API int OcrGetLayoutStrategy(OCR_HANDLE handle, char *szBuf, int nLen);

_QM_OCR_API int OcrGetLayoutStrategyCount(void);

// Returns 1 for a valid index. Each optional buffer is truncated to capacity - 1 and NUL-terminated.
_QM_OCR_API int OcrGetLayoutStrategyInfo(int index, char *szKey, int keyLen, char *szLabel,
                                         int labelLen, char *szDesc, int descLen);

// Legacy load check only: returns a boolean, not a usable OCR/table handle.
_QM_OCR_API OCR_BOOL OcrInitTable(const char *szTableModel, const char *szTableDict, int nThreads);

_QM_OCR_API OCR_HANDLE OcrInitTableEmbedded(int nThreads);

_QM_OCR_API void OcrSetTableMode(OCR_HANDLE handle, int mode);

// SLANet calls fail and clear table results if no table model is loaded.
// Bordered table mode (1) does not require a table model.
_QM_OCR_API OCR_BOOL OcrDetectTable(OCR_HANDLE handle, const char *imgPath, const char *imgName,
                                    OCR_PARAM *pParam);

_QM_OCR_API OCR_BOOL OcrDetectTableMem(OCR_HANDLE handle, const unsigned char *imgData, int imgSize,
                                       OCR_PARAM *pParam);

_QM_OCR_API int OcrGetTableLen(OCR_HANDLE handle);

_QM_OCR_API int OcrGetTableResult(OCR_HANDLE handle, char *szBuf, int nLen);

_QM_OCR_API int OcrGetTableResultMem(OCR_HANDLE handle, char **szBuf);

_QM_OCR_API float OcrGetTableStructureScore(OCR_HANDLE handle);

_QM_OCR_API int OcrGetTableOcrText(OCR_HANDLE handle, char *szBuf, int nLen);

_QM_OCR_API int OcrGetTableCellCount(OCR_HANDLE handle);

// All four output pointers are required. Invalid arguments return 0 without writing.
_QM_OCR_API int OcrGetTableCell(OCR_HANDLE handle, int index, int *x1, int *y1, int *x2, int *y2);

#ifdef __cplusplus
}
#endif //__cplusplus
#endif //__OCR_LITE_C_API_H__
