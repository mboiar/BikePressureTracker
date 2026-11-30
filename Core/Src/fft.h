#ifndef FFT_H
#define FFT_H

#include "ADXL.h"
#include <stdint.h>

#define FFT_SIZE 4096U
#define FFT_SAMPLE_RATE_HZ 800U
#define FFT_FIRST_BIN 3U
#define FFT_LAST_BIN 512U
#define FFT_BIN_COUNT (FFT_LAST_BIN - FFT_FIRST_BIN + 1U)

typedef enum
{
    FFT_OK,
    FFT_ERR
} fft_status_t;

typedef struct
{
    uint16_t freq_sampling;
} fft_config_t;

/** Output is axis-major uint16_t magnitudes in milligravity, bins 3 through 512. */
fft_status_t fft_init(const fft_config_t *config);
fft_status_t fft_process_frame(const uint8_t *frame, uint16_t *spectrum);

#endif /* FFT_H */
