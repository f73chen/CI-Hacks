// Records the microphone as raw samples and returns 16 kHz mono 16-bit WAV, about 32 kB per second.
// Cohere Transcribe takes flac, mp3, ogg, or wav, but browsers record webm (Chrome) or mp4 (Safari).
// An earlier version recorded webm and decoded it in the browser, but Chrome sometimes couldn't decode its
// own microphone recordings ("Unable to decode audio data"). Capturing raw samples skips that step.

const WORKLET = `
class PcmCapture extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) this.port.postMessage(channel.slice(0));
    return true;
  }
}
registerProcessor("pcm-capture", PcmCapture);
`;

const RATE = 16_000;

export type Recording = { stop: () => Promise<Blob>; cancel: () => void };

export async function startRecording(stream: MediaStream): Promise<Recording> {
  const context = new AudioContext();
  const parts: Float32Array[] = [];
  let source: MediaStreamAudioSourceNode | null = null;
  let finished = false;
  const finish = () => {
    if (finished) return;
    finished = true;
    source?.disconnect();
    stream.getTracks().forEach((track) => track.stop());
    void context.close();
  };
  try {
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" }));
    try {
      await context.audioWorklet.addModule(url);
    } finally {
      URL.revokeObjectURL(url);
    }
    await context.resume();
    source = context.createMediaStreamSource(stream);
    const capture = new AudioWorkletNode(context, "pcm-capture");
    capture.port.onmessage = (event: MessageEvent<Float32Array>) => { if (!finished) parts.push(event.data); };
    // The worklet only runs while connected to the output, so it feeds a muted gain node.
    const mute = context.createGain();
    mute.gain.value = 0;
    source.connect(capture).connect(mute).connect(context.destination);
  } catch (failure) {
    finish();
    throw failure;
  }

  return {
    cancel: finish,
    async stop() {
      const rate = context.sampleRate;
      await new Promise((resolve) => setTimeout(resolve, 80));
      finish();
      const length = parts.reduce((total, part) => total + part.length, 0);
      if (length < rate / 4) throw new Error("too short");
      const samples = new Float32Array(length);
      let offset = 0;
      for (const part of parts) {
        samples.set(part, offset);
        offset += part.length;
      }
      return encodeWav(await resample(samples, rate), RATE);
    }
  };
}

async function resample(samples: Float32Array, from: number): Promise<Float32Array> {
  if (from === RATE) return samples;
  const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(samples.length * RATE / from)), RATE);
  const buffer = offline.createBuffer(1, samples.length, from);
  buffer.getChannelData(0).set(samples);
  const source = offline.createBufferSource();
  source.buffer = buffer;
  source.connect(offline.destination);
  source.start();
  return (await offline.startRendering()).getChannelData(0);
}

function encodeWav(samples: Float32Array, rate: number): Blob {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i += 1) view.setUint8(offset + i, value.charCodeAt(i));
  };
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, i) => {
    const clipped = Math.max(-1, Math.min(1, sample));
    view.setInt16(44 + i * 2, clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff, true);
  });
  return new Blob([view.buffer], { type: "audio/wav" });
}
