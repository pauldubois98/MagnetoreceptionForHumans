/* The bootloader lives in the last 2 KB of flash. It must not need initialised RAM:
   nothing copies .data at start, and constants would be looked up in RAM. */
MEMORY { flash (rx) : ORIGIN = 0x7800, LENGTH = 2K }
ENTRY(_start)
__program = 0;
SECTIONS
{
  .text : { KEEP(*(.boot)) *(.text .text.*) } > flash
  .forbidden : { *(.data .data.* .rodata .rodata.* .bss .bss.* COMMON) } > flash
  ASSERT(SIZEOF(.forbidden) == 0, "constants or statics are not allowed here")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.debug*) }
}
