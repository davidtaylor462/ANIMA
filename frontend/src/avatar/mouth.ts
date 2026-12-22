/** How her mouth should look for the sound being played right now. */
export function mouthShape(samples: Float32Array, spectrum: Uint8Array, sampleRate: number) {
  const level = Math.sqrt(samples.reduce((sum, v) => sum + v * v, 0) / samples.length)
  const open = level < 0.008 ? 0 : Math.min(1, Math.sqrt((level - 0.008) / 0.18))
  const binHz = sampleRate / (2 * spectrum.length)
  let total = 0
  let weighted = 0
  for (let i = Math.ceil(80 / binHz); i < spectrum.length && i * binHz <= 5000; i++) {
    total += spectrum[i]
    weighted += spectrum[i] * i * binHz
  }
  // The centre of the sound: "oo" and "oh" sit low, "ee" and "s" sit high.
  const wide = total ? Math.max(-1, Math.min(1, (weighted / total - 1100) / 900)) : 0
  return { open, wide }
}
