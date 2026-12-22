import type { ClientMessage, ServerMessage } from './events'

export interface Connection {
  send(message: ClientMessage): void
  close(): void
  mic: MediaStream
  remote: MediaStream
}

export interface Handlers {
  onMessage(message: ServerMessage): void
  onDropped(): void
}

/** Wait for ICE candidates: the server takes a single offer, with no trickling. */
function gathered(pc: RTCPeerConnection): Promise<void> {
  return new Promise((resolve) => {
    if (pc.iceGatheringState === 'complete') return resolve()
    const timer = setTimeout(resolve, 2000)
    pc.addEventListener('icegatheringstatechange', () => {
      if (pc.iceGatheringState === 'complete') {
        clearTimeout(timer)
        resolve()
      }
    })
  })
}

export async function connect(handlers: Handlers): Promise<Connection> {
  const mic = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  const pc = new RTCPeerConnection()
  // Chrome only feeds a remote stream to Web Audio once an audio element plays it.
  const speaker = new Audio()
  speaker.autoplay = true
  let closed = false

  const close = () => {
    closed = true
    mic.getTracks().forEach((track) => track.stop())
    speaker.srcObject = null
    pc.close()
  }
  const dropped = () => {
    if (closed) return
    close()
    handlers.onDropped()
  }

  try {
    const remote = new Promise<MediaStream>((resolve) => {
      pc.ontrack = (event) => {
        const stream = event.streams[0] ?? new MediaStream([event.track])
        speaker.srcObject = stream
        resolve(stream)
      }
    })
    const channel = pc.createDataChannel('events')
    channel.onmessage = (event) => handlers.onMessage(JSON.parse(event.data) as ServerMessage)
    channel.onclose = dropped
    pc.onconnectionstatechange = () => {
      if (pc.connectionState === 'failed' || pc.connectionState === 'closed') dropped()
    }
    mic.getTracks().forEach((track) => pc.addTrack(track, mic))

    await pc.setLocalDescription(await pc.createOffer())
    await gathered(pc)
    const response = await fetch('/offer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sdp: pc.localDescription!.sdp, type: pc.localDescription!.type }),
    })
    if (!response.ok) throw new Error(`The server refused the connection (HTTP ${response.status}).`)
    await pc.setRemoteDescription(await response.json())

    return {
      mic,
      remote: await remote,
      close,
      send(message) {
        if (channel.readyState === 'open') channel.send(JSON.stringify(message))
      },
    }
  } catch (error) {
    close()
    throw error
  }
}
