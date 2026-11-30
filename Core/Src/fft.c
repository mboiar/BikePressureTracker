#include "fft.h"

#include "ADXL.h"
#include "arm_math.h"

#define GRAVITY_SCALE 1000.0f

typedef struct
{
    arm_rfft_fast_instance_f32 rfft;
    float32_t window[FFT_SIZE];
    float32_t input[FFT_SIZE];
    float32_t output[FFT_SIZE];
    float32_t amplitude_scale;
} fft_state_t;

static fft_state_t fft;

fft_status_t fft_init(const fft_config_t *config)
{
    if (config == NULL || config->freq_sampling != FFT_SAMPLE_RATE_HZ)
    {
        return FFT_ERR;
    }

    if (arm_rfft_fast_init_f32(&fft.rfft, FFT_SIZE) != ARM_MATH_SUCCESS)
    {
        return FFT_ERR;
    }

    float32_t window_sum = 0.0f;
    for (uint32_t i = 0; i < FFT_SIZE; ++i)
    {
        fft.window[i] = 0.5f * (1.0f - arm_cos_f32(2.0f * PI * i / (FFT_SIZE - 1U)));
        window_sum += fft.window[i];
    }

    fft.amplitude_scale = 2.0f / window_sum;
    return FFT_OK;
}

fft_status_t fft_process_frame(const uint8_t *frame, uint16_t *spectrum)
{
    if (frame == NULL || spectrum == NULL)
    {
        return FFT_ERR;
    }

    for (uint32_t axis = 0; axis < ADXL_NUM_AXES; ++axis)
    {
        const volatile uint8_t *sample = &frame[axis * 2U];
        float32_t mean = 0.0f;

        for (uint32_t i = 0; i < FFT_SIZE; ++i, sample += ADXL_BYTES_PER_SAMPLE)
        {
            uint16_t raw_bits = (uint16_t)sample[0] | ((uint16_t)sample[1] << 8);
            int16_t raw = (int16_t)raw_bits;
            fft.input[i] = adxl_get_scaled(raw, (uint8_t)axis);
            mean += fft.input[i];
        }

        mean /= FFT_SIZE;
        for (uint32_t i = 0; i < FFT_SIZE; ++i)
        {
            fft.input[i] = (fft.input[i] - mean) * fft.window[i];
        }

        arm_rfft_fast_f32(&fft.rfft, fft.input, fft.output, 0);

        for (uint32_t bin = FFT_FIRST_BIN; bin <= FFT_LAST_BIN; ++bin)
        {
            float32_t real = fft.output[2U * bin];
            float32_t imag = fft.output[2U * bin + 1U];
            float32_t magnitude;
            arm_sqrt_f32(real * real + imag * imag, &magnitude);

            float32_t milligravity = magnitude * fft.amplitude_scale * GRAVITY_SCALE;
            uint32_t index = axis * FFT_BIN_COUNT + (bin - FFT_FIRST_BIN);
            spectrum[index] = (milligravity >= 65535.0f)
                                  ? UINT16_MAX
                                  : (uint16_t)(milligravity + 0.5f);
        }
    }

    return FFT_OK;
}
