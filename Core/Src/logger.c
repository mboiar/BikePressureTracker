#include "logger.h"

#include "usart.h"
#include <string.h>

#define LOGGER_PACKET_SIZE 64U
#define LOGGER_HEADER_SIZE 12U
#define LOGGER_CRC_SIZE 2U
#define LOGGER_PAYLOAD_SIZE (LOGGER_PACKET_SIZE - LOGGER_HEADER_SIZE)
#define LOGGER_CHUNK_INTERVAL_MS 50U
#define LOGGER_VERSION 1U

static uint8_t packet[LOGGER_PACKET_SIZE];
static const uint8_t *frame_data;
static uint16_t frame_size;
static uint16_t frame_id;
static uint16_t chunk_index;
static uint16_t chunk_count;
static uint16_t frame_offset;
static uint8_t current_payload_size;
static uint32_t last_chunk_tick;
static bool frame_active;
static volatile bool dma_active;
static volatile bool chunk_complete;
static volatile bool dma_error;
static volatile bool tx_error;

static uint16_t crc16_update(uint16_t crc, const uint8_t *data, uint16_t size)
{
    for (uint16_t i = 0; i < size; ++i)
    {
        crc ^= (uint16_t)data[i] << 8;
        for (uint8_t bit = 0; bit < 8U; ++bit)
        {
            crc = (crc & 0x8000U) ? (uint16_t)((crc << 1) ^ 0x1021U)
                                  : (uint16_t)(crc << 1);
        }
    }

    return crc;
}

bool logger_is_busy(void)
{
    return frame_active || dma_active;
}

bool logger_has_error(void)
{
    return tx_error;
}

bool logger_send_frame(const uint8_t *data, uint16_t size)
{
    if (data == NULL || size == 0U || logger_is_busy() || tx_error)
    {
        return false;
    }

    frame_data = data;
    frame_size = size;
    frame_offset = 0U;
    chunk_index = 0U;
    chunk_count = (uint16_t)((size + LOGGER_PAYLOAD_SIZE - 1U) / LOGGER_PAYLOAD_SIZE);
    ++frame_id;
    frame_active = true;
    return true;
}

void logger_service(void)
{
    if (dma_error)
    {
        dma_error = false;
        dma_active = false;
        tx_error = true;
        frame_active = false;
        frame_data = NULL;
        return;
    }

    if (!frame_active || dma_active)
    {
        return;
    }

    if (chunk_complete)
    {
        chunk_complete = false;
        frame_offset += current_payload_size;
        ++chunk_index;

        if (frame_offset >= frame_size)
        {
            frame_active = false;
            frame_data = NULL;
            return;
        }
    }

    if (chunk_index != 0U &&
        (uint32_t)(HAL_GetTick() - last_chunk_tick) < LOGGER_CHUNK_INTERVAL_MS)
    {
        return;
    }

    uint16_t remaining = frame_size - frame_offset;
    current_payload_size = (remaining > LOGGER_PAYLOAD_SIZE)
                               ? LOGGER_PAYLOAD_SIZE
                               : (uint8_t)remaining;

    packet[0] = 'S';
    packet[1] = 'P';
    packet[2] = LOGGER_VERSION;
    packet[3] = (uint8_t)frame_id;
    packet[4] = (uint8_t)(frame_id >> 8);
    packet[5] = (uint8_t)chunk_index;
    packet[6] = (uint8_t)(chunk_index >> 8);
    packet[7] = (uint8_t)chunk_count;
    packet[8] = (uint8_t)(chunk_count >> 8);
    packet[9] = current_payload_size;

    memcpy(&packet[LOGGER_HEADER_SIZE], &frame_data[frame_offset], current_payload_size);

    uint16_t crc = crc16_update(0xFFFFU, packet, LOGGER_HEADER_SIZE - LOGGER_CRC_SIZE);
    crc = crc16_update(crc, &packet[LOGGER_HEADER_SIZE], current_payload_size);
    packet[10] = (uint8_t)crc;
    packet[11] = (uint8_t)(crc >> 8);

    dma_active = true;
    chunk_complete = false;
    HAL_StatusTypeDef status = HAL_UART_Transmit_DMA(
        &huart1, packet, LOGGER_HEADER_SIZE + current_payload_size);

    if (status == HAL_OK)
    {
        last_chunk_tick = HAL_GetTick();
    }
    else
    {
        dma_active = false;

        if (status != HAL_BUSY)
        {
            tx_error = true;
            frame_active = false;
            frame_data = NULL;
        }
    }
}

void HAL_UART_TxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart == &huart1 && dma_active)
    {
        dma_active = false;
        chunk_complete = true;
    }
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
    if (huart == &huart1 && dma_active)
    {
        dma_error = true;
    }
}
