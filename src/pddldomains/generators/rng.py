"""Generadores de números aleatorios de C, para portar generadores exactamente.

Los generadores de problemas escritos en C y C++ usan los de la biblioteca de C. Para que un
port a Python dé, con la misma semilla, exactamente el mismo problema que el original, hay
que reproducir la misma secuencia:

* :class:`GlibcRandom`: ``srandom``/``random`` y ``srand``/``rand`` de glibc (son el mismo
  generador: el aditivo con realimentación de tipo 3, de 31 palabras);
* :class:`Drand48`: ``srand48``/``drand48`` (POSIX, igual en todas las plataformas);
* :func:`f32`: el redondeo a ``float`` de 32 bits, para reproducir las cuentas en ``float``.

Los tests los comparan con la propia biblioteca de C.
"""

import struct

#: ``RAND_MAX`` de glibc.
RAND_MAX = 2**31 - 1


class GlibcRandom:
    """``srandom(seed)`` y ``random()`` de glibc (``rand()`` es el mismo)."""

    def __init__(self, seed: int) -> None:
        seed &= 0xFFFFFFFF
        word = seed - 2**32 if seed >= 2**31 else seed  # int32_t
        if word == 0:
            word = 1
        state = [word]
        for _index in range(1, 31):
            # 16807 * word % 2147483647 sin desbordar 31 bits (Schrage), como glibc.
            hi, lo = int(word / 127773), word - int(word / 127773) * 127773
            word = 16807 * lo - 2836 * hi
            if word < 0:
                word += 2147483647
            state.append(word)
        self._state = [value & 0xFFFFFFFF for value in state]
        self._front = 3  # índices como fptr y rptr de glibc
        self._rear = 0
        for _index in range(310):
            self.random()

    def random(self) -> int:
        """El siguiente ``random()``: un entero en [0, RAND_MAX]."""
        state = self._state
        value = (state[self._front] + state[self._rear]) & 0xFFFFFFFF
        state[self._front] = value
        self._front = (self._front + 1) % 31
        self._rear = (self._rear + 1) % 31
        return value >> 1

    rand = random


class Drand48:
    """``srand48(seed)`` y ``drand48()``: el congruencial lineal de 48 bits de POSIX."""

    def __init__(self, seed: int) -> None:
        self.state = ((seed & 0xFFFFFFFF) << 16) | 0x330E

    def random(self) -> float:
        """El siguiente ``drand48()``: un real en [0, 1)."""
        self.state = (self.state * 0x5DEECE66D + 0xB) & 0xFFFFFFFFFFFF
        return self.state / 2**48


def f32(value: float) -> float:
    """``value`` redondeado a ``float`` de 32 bits (como al guardarlo en un ``float`` de C).

    El resultado de sumar, restar, multiplicar o dividir dos ``float`` es el de hacerlo en
    doble precisión y redondear después, así que con esto se reproducen las cuentas en
    ``float`` de C.
    """
    return float(struct.unpack("f", struct.pack("f", value))[0])
