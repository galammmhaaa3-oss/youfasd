import os
import asyncio
import edge_tts

from config import ROOT_DIR, get_tts_voice

class TTS:
    def __init__(self) -> None:
        voice = get_tts_voice()
        # Default to a reliable edge-tts voice if configured with old KittenTTS voice names
        if not voice or voice in ["Jasper", "Kitten", "Default"]:
            voice = "en-US-ChristopherNeural"
        self._voice = voice

    def synthesize(self, text, output_file=os.path.join(ROOT_DIR, ".mp", "audio.wav")):
        async def _synthesize_async():
            communicate = edge_tts.Communicate(text, self._voice)
            await communicate.save(output_file)
        
        asyncio.run(_synthesize_async())
        return output_file

