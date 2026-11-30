#ifndef LOGGER_H
#define LOGGER_H

#include <stdint.h>
#include <stdbool.h>

bool logger_is_busy(void);
bool logger_has_error(void);
bool logger_send_frame(const uint8_t *data, uint16_t size);
void logger_service(void);

#endif /* LOGGER_H */