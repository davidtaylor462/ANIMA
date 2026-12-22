import { useEffect, useReducer, useRef, useState } from 'react'
import { useResponseTimer } from './audio/useResponseTimer'
import type { Forged } from './avatar/forge'
import { browserStorage, loadCharacter, removeCharacter, saveCharacter, type Stored } from './avatar/store'
import { useCharacter } from './avatar/useCharacter'
import { CharacterForge } from './components/CharacterForge'
import { Avatar } from './components/Avatar'
import { Camera } from './components/Camera'
import { Controls, type Phase } from './components/Controls'
import { Moments } from './components/Moments'
import { MoodPanel } from './components/MoodPanel'
import { LatencyPanel } from './components/LatencyPanel'
import { MemoryInspector } from './components/MemoryInspector'
import { Transcript } from './components/Transcript'
import { TurnPanel } from './components/TurnPanel'
import { initial, sessionReducer } from './state/session'
import { connect, type Connection } from './transport/connection'

function describe(error: unknown): string {
  if (error instanceof DOMException && error.name === 'NotAllowedError') {
    return 'Microphone access is blocked. Allow it in the browser and press Start.'
  }
  return error instanceof Error ? error.message : 'Could not connect.'
}

export default function App() {
  const [state, dispatch] = useReducer(sessionReducer, initial)
  const [phase, setPhase] = useState<Phase>('idle')
  const [connection, setConnection] = useState<Connection | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [stored, setStored] = useState<Stored | null>(() => loadCharacter(browserStorage()))
  const character = useCharacter(stored)
  const useFace = ({ image, rig }: Forged) => {
    setStored({ image, rig })
    return saveCharacter(browserStorage(), image, rig)
  }
  const removeFace = () => {
    removeCharacter(browserStorage())
    setStored(null)
  }
  const awaiting = useRef<number | null>(null)
  awaiting.current = state.awaiting

  useResponseTimer(connection, state.awaiting, (ms) => {
    const turn = awaiting.current
    if (turn === null) return
    awaiting.current = null
    dispatch({ type: 'response_time', turn_id: turn, ms })
    connection?.send({ type: 'client_timing', turn_id: turn, response_ms: ms })
  })

  useEffect(() => () => connection?.close(), [connection])

  const start = async () => {
    setFailure(null)
    setPhase('connecting')
    dispatch({ type: 'reset' })
    try {
      const opened = await connect({
        onMessage: dispatch,
        onDropped: () => {
          setConnection(null)
          setPhase('dropped')
        },
      })
      setConnection(opened)
      setPhase('live')
    } catch (error) {
      setFailure(describe(error))
      setPhase('idle')
    }
  }

  const stop = () => {
    setConnection(null) // the effect above closes it
    setPhase('idle')
  }

  const banner = failure ?? state.error
  return (
    <main className="mx-auto max-w-5xl space-y-4 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold tracking-widest">ANIMA</h1>
        <Controls phase={phase} status={state.status} onStart={start} onStop={stop} />
      </header>
      {banner && (
        <p role="alert" className="rounded-md border border-red-500/40 bg-red-950/40 px-3 py-2 text-sm text-red-200">
          {banner}
        </p>
      )}
      <div className="grid gap-4 md:grid-cols-[1fr_20rem]">
        <div className="space-y-4">
          <Avatar character={character} stream={connection?.remote} mood={state.mood} status={state.status} decision={state.decision} />
          <Moments moments={state.moments} character={character} onRemove={(id) => dispatch({ type: 'remove_moment', id })} />
          <Transcript lines={state.lines} />
        </div>
        <div className="space-y-4">
          <CharacterForge custom={stored !== null} onUse={useFace} onRemove={removeFace} />
          <TurnPanel decision={state.decision} />
          {/* The server sends a mood only when the emotion system is on. */}
          {state.mood && <MoodPanel mood={state.mood} />}
          {connection && state.mood && <Camera send={connection.send} />}
          <LatencyPanel state={state} />
          {state.memories && (
            <MemoryInspector
              items={state.memories}
              changed={state.changed}
              used={state.used}
              problem={state.memoryProblem}
              send={connection?.send}
            />
          )}
        </div>
      </div>
    </main>
  )
}
