import { useEffect, useRef } from 'react'
import type { Connection } from '../transport/connection'
import { ResponseTimer } from './responseTimer'

/** Samples both audio streams every 10 ms and reports each measured response time. */
export function useResponseTimer(
  connection: Connection | null,
  awaiting: number | null,
  onMeasured: (ms: number) => void,
) {
  const timer = useRef(new ResponseTimer())
  useEffect(() => {
    if (awaiting === null) timer.current.disarm()
    else timer.current.arm()
  }, [awaiting])

  const callback = useRef(onMeasured)
  callback.current = onMeasured

  useEffect(() => {
    if (!connection) return
    const context = new AudioContext()
    void context.resume()
    const meter = (stream: MediaStream) => {
      const analyser = context.createAnalyser()
      analyser.fftSize = 512
      context.createMediaStreamSource(stream).connect(analyser)
      const samples = new Float32Array(analyser.fftSize)
      return () => {
        analyser.getFloatTimeDomainData(samples)
        return Math.sqrt(samples.reduce((sum, v) => sum + v * v, 0) / samples.length)
      }
    }
    const mic = meter(connection.mic)
    const remote = meter(connection.remote)
    const interval = setInterval(() => {
      const measured = timer.current.push(performance.now(), mic(), remote())
      if (measured !== null) callback.current(measured)
    }, 10)
    return () => {
      clearInterval(interval)
      void context.close()
    }
  }, [connection])
}
