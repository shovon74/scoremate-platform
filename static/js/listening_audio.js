/* ═══════════════════════════════════════════════════════════
   listening_audio.js — one audio controller for the listening player

   Wraps a single detached <audio> element so re-rendering the question
   panel never interrupts playback. The player draws its own controls.

     const a = new LTAudio();
     a.on('time', t => …); a.on('ended', …); a.on('error', …); a.on('meta', d => …)
     a.load(src, fallbackDuration); a.play(); a.seek(12.5); a.skip(-10); a.setRate(1.25)
     a.lock(true)   // Mock mode: resume immediately if anything pauses playback
     a.destroy()
   ═══════════════════════════════════════════════════════════ */
(function () {
  class LTAudio {
    constructor() {
      this.el = new Audio();
      this.el.preload = 'auto';
      this.handlers = {};
      this.locked = false;
      this.failed = false;
      this.fallbackDuration = 0;
      this._wantPlaying = false;

      this.el.addEventListener('timeupdate', () => this._emit('time', this.el.currentTime));
      this.el.addEventListener('loadedmetadata', () => this._emit('meta', this.duration));
      this.el.addEventListener('play',  () => this._emit('state', 'playing'));
      this.el.addEventListener('pause', () => {
        this._emit('state', 'paused');
        // Mock mode: playback may only stop when the section ends.
        if (this.locked && this._wantPlaying && !this.el.ended) {
          setTimeout(() => { if (this.locked && this._wantPlaying) this.el.play().catch(() => {}); }, 50);
        }
      });
      this.el.addEventListener('ended', () => {
        this._wantPlaying = false;
        this._emit('ended');
      });
      this.el.addEventListener('error', () => {
        if (!this.el.getAttribute('src')) return;
        this.failed = true;
        this._emit('error', this.el.error);
      });
    }

    on(event, fn) { (this.handlers[event] = this.handlers[event] || []).push(fn); return this; }
    _emit(event, arg) { (this.handlers[event] || []).forEach(fn => { try { fn(arg); } catch (e) { console.error(e); } }); }

    load(src, fallbackDuration) {
      this._wantPlaying = false;
      this.failed = false;
      this.fallbackDuration = Number(fallbackDuration) || 0;
      this.el.pause();
      if (src) {
        this.el.src = src;
        this.el.load();
      } else {
        this.el.removeAttribute('src');
        this.failed = true;
      }
    }

    play() {
      this._wantPlaying = true;
      if (this.failed) return Promise.resolve(false);
      return this.el.play().then(() => true).catch(err => {
        console.warn('Audio play failed:', err);
        return false;
      });
    }

    pause() { this._wantPlaying = false; this.el.pause(); }
    toggle() { return this.el.paused ? this.play() : (this.pause(), Promise.resolve(false)); }

    seek(seconds) {
      const d = this.duration;
      this.el.currentTime = Math.max(0, d ? Math.min(seconds, d) : seconds);
    }
    skip(delta) { this.seek(this.el.currentTime + delta); }
    setRate(rate) { this.el.playbackRate = rate; }
    setVolume(v) { this.el.volume = Math.max(0, Math.min(1, v)); }
    lock(flag) { this.locked = !!flag; }

    get currentTime() { return this.el.currentTime || 0; }
    get paused() { return this.el.paused; }
    get duration() {
      const d = this.el.duration;
      return Number.isFinite(d) && d > 0 ? d : this.fallbackDuration;
    }

    destroy() {
      this.locked = false;
      this._wantPlaying = false;
      this.handlers = {};
      this.el.pause();
      this.el.removeAttribute('src');
      this.el.load();
    }
  }

  window.LTAudio = LTAudio;
})();
