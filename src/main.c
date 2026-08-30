#include "adc_dma.h"

#include <errno.h>
#include <stdlib.h>

#include <zephyr/kernel.h>
#include <zephyr/shell/shell.h>

static int cmd_adc_status(const struct shell *sh,
			  size_t argc, char **argv)
{
	ARG_UNUSED(argc);
	ARG_UNUSED(argv);

	struct adc_stream_stats stats;

	adc_dma_get_stats(&stats);

	shell_print(sh, "running: %s",
		    stats.running ? "yes" : "no");
	shell_print(sh, "rate: %u samples/s",
		    ADC_SAMPLE_RATE);
	shell_print(sh, "block: %u samples",
		    ADC_SAMPLES_PER_BLOCK);
	shell_print(sh, "produced: %u",
		    stats.produced_blocks);
	shell_print(sh, "sent: %u",
		    stats.sent_blocks);
	shell_print(sh, "dropped: %u",
		    stats.dropped_blocks);
	shell_print(sh, "DMA errors: %u",
		    stats.dma_errors);
	shell_print(sh, "remaining: %u",
		    stats.blocks_remaining);

	return 0;
}

static int cmd_adc_start(const struct shell *sh,
			 size_t argc, char **argv)
{
	uint32_t blocks = 100;

	if (argc == 2) {
		char *end;
		unsigned long value;

		value = strtoul(argv[1], &end, 10);

		if (*end != '\0' ||
		    value == 0 ||
		    value > 1000000) {
			shell_error(sh,
				    "usage: adc start [blocks]");
			return -EINVAL;
		}

		blocks = (uint32_t)value;
	}

	int ret = adc_dma_start(blocks);

	if (ret != 0) {
		shell_error(sh, "start failed: %d", ret);
		return ret;
	}

	shell_print(sh,
		    "binary capture started: %u blocks",
		    blocks);

	return 0;
}

static int cmd_adc_stop(const struct shell *sh,
			size_t argc, char **argv)
{
	ARG_UNUSED(argc);
	ARG_UNUSED(argv);

	adc_dma_stop();
	shell_print(sh, "ADC stopped");

	return 0;
}

SHELL_STATIC_SUBCMD_SET_CREATE(
	adc_commands,
	SHELL_CMD(status, NULL,
		  "Show ADC/DMA status",
		  cmd_adc_status),
	SHELL_CMD_ARG(start, NULL,
		      "Start capture: adc start [blocks]",
		      cmd_adc_start, 1, 1),
	SHELL_CMD(stop, NULL,
		  "Stop capture",
		  cmd_adc_stop),
	SHELL_SUBCMD_SET_END
);

SHELL_CMD_REGISTER(adc,
		   &adc_commands,
		   "ADC DMA commands",
		   NULL);

int main(void)
{
	int ret = adc_dma_init();

	if (ret != 0) {
		printk("ADC DMA init failed: %d\n", ret);
		return 0;
	}

	printk("ADC DMA stream ready\n");
	printk("Input: GP26 / ADC0\n");
	printk("Rate: 400000 samples/s\n");

	return 0;
}
