/**
 * Procedural Web Audio synthesizer for tactile 3D chess and host reaction sounds.
 * Requires zero external audio assets.
 */
export class SoundFX {
  private ctx: AudioContext | null = null;
  public enabled = true;

  private ensureCtx(): AudioContext | null {
    if (!this.enabled) return null;
    if (!this.ctx) {
      const AudioCtor = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtor) return null;
      this.ctx = new AudioCtor();
    }
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume();
    }
    return this.ctx;
  }

  private tone(freq: number, endFreq: number, duration: number, type: OscillatorType, gainVal: number, delay = 0): void {
    const ctx = this.ensureCtx();
    if (!ctx) return;

    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    osc.frequency.exponentialRampToValueAtTime(Math.max(40, endFreq), now + duration);

    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(gainVal, now + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration + 0.02);
  }

  public playSelect(): void {
    this.tone(540, 740, 0.09, 'sine', 0.08);
  }

  public playMove(): void {
    this.tone(240, 110, 0.11, 'triangle', 0.16);
    this.tone(480, 320, 0.08, 'sine', 0.06, 0.02);
  }

  public playCapture(): void {
    this.tone(360, 120, 0.16, 'sawtooth', 0.12);
    this.tone(660, 990, 0.16, 'triangle', 0.11, 0.03);
    this.tone(990, 1320, 0.18, 'sine', 0.09, 0.07);
  }

  public playCheck(): void {
    this.tone(523.25, 493.88, 0.14, 'triangle', 0.14);
    this.tone(783.99, 739.99, 0.22, 'triangle', 0.14, 0.09);
  }

  public playVictory(won: boolean): void {
    const notes = won ? [523.25, 659.25, 783.99, 1046.5] : [440, 392, 349.23, 293.66];
    notes.forEach((n, idx) => {
      this.tone(n, n * 1.01, 0.24, 'triangle', 0.13, idx * 0.11);
    });
  }

  public playHostChirp(mood: 'happy' | 'thinking' | 'excited' | 'shocked'): void {
    if (mood === 'excited') {
      this.tone(440, 660, 0.08, 'sine', 0.06);
      this.tone(660, 880, 0.10, 'sine', 0.06, 0.07);
    } else if (mood === 'shocked') {
      this.tone(620, 380, 0.14, 'triangle', 0.07);
    } else if (mood === 'thinking') {
      this.tone(390, 420, 0.09, 'sine', 0.05);
    } else {
      this.tone(480, 560, 0.08, 'sine', 0.05);
    }
  }
}
