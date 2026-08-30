#ifndef STREAM_PROTOCOL_H
#define STREAM_PROTOCOL_H

#include <stdint.h>

#define ADC_FRAME_MAGIC 0x31434441u /* "ADC1" Little Endian */

struct __attribute__((packed)) adc_frame_header {
	uint32_t magic;
	uint32_t sequence;
	uint32_t sample_rate;
	uint16_t sample_count;
	uint16_t flags;
	uint32_t dropped_blocks;
};

#endif /* STREAM_PROTOCOL_H */
