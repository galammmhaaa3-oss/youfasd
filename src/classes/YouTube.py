import re
import base64
import json
import time
import os
import requests
import assemblyai as aai

from utils import *
from cache import *
from .Tts import TTS
from llm_provider import generate_text
from config import *
from status import *
from uuid import uuid4
from constants import *
from typing import List
from moviepy.editor import *
from termcolor import colored
from moviepy.video.fx.all import crop, loop
from moviepy.config import change_settings
from moviepy.video.tools.subtitles import SubtitlesClip
from datetime import datetime

# استيراد مكتبات إصلاح الحروف والاتجاهات للغة العربية
import arabic_reshaper
from bidi.algorithm import get_display

# Set ImageMagick Path
change_settings({"IMAGEMAGICK_BINARY": get_imagemagick_path()})

def get_pixabay_api_key() -> str:
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        try:
            from config import ROOT_DIR
            import json
            config_path = os.path.join(ROOT_DIR, "config.json")
            if os.path.exists(config_path):
                with open(config_path, "r") as file:
                    key = json.load(file).get("pixabay_api_key", "")
        except Exception:
            pass
    return key or ""


class YouTube:
    """
    Class for YouTube Automation.

    Steps to create a YouTube Short:
    1. Generate a topic [DONE]
    2. Generate a script [DONE]
    3. Generate metadata (Title, Description, Tags) [DONE]
    4. Generate AI Image Prompts [DONE]
    5. Generate Images based on generated Prompts [DONE]
    6. Convert Text-to-Speech [DONE]
    7. Show images each for n seconds, n: Duration of TTS / Amount of images [DONE]
    8. Combine Concatenated Images with the Text-to-Speech [DONE]
    """

    def __init__(
        self,
        account_uuid: str,
        account_nickname: str,
        fp_profile_path: str,
        niche: str,
        language: str,
    ) -> None:
        """
        Constructor for YouTube Class.
        """
        self._account_uuid: str = account_uuid
        self._account_nickname: str = account_nickname
        self._fp_profile_path: str = fp_profile_path
        self._niche: str = niche
        self._language: str = language
        self.images = []
        self.subject = ""
        self.script = ""
        self.metadata = {}
        self.image_prompts = []
        self.tts_path = ""
        self.video_path = ""
        self.uploaded_video_url = ""
        self.channel_id = ""

    @property
    def niche(self) -> str:
        """
        Getter Method for the niche.

        Returns:
            niche (str): The niche
        """
        return self._niche

    @property
    def language(self) -> str:
        """
        Getter Method for the language to use.

        Returns:
            language (str): The language
        """
        return self._language

    def generate_response(self, prompt: str, model_name: str = None) -> str:
        """
        Generates an LLM Response based on a prompt and the user-provided model.

        Args:
            prompt (str): The prompt to use in the text generation.

        Returns:
            response (str): The generated AI Response.
        """
        return generate_text(prompt, model_name=model_name)

    def generate_topic(self) -> str:
        """
        Generates a topic based on the YouTube Channel niche.

        Returns:
            topic (str): The generated topic.
        """
        completion = self.generate_response(
            f"Please generate a specific video idea that takes about the following topic: {self.niche}. Make it exactly one sentence. Only return the topic, nothing else."
        )

        if not completion:
            error("Failed to generate Topic.")

        self.subject = completion
        return completion

    def generate_script(self) -> str:
        """
        Generate a script for a video, depending on the subject of the video, the number of paragraphs, and the AI model.

        Returns:
            script (str): The script of the video.
        """
        sentence_length = get_script_sentence_length()
        prompt = f"""
        Generate a script for a video in {sentence_length} sentences, depending on the subject of the video.

        The script is to be returned as a string with the specified number of paragraphs.

        Here is an example of a string:
            "This is an example string."

        Do not under any circumstance reference this prompt in your response.

        Get straight to the point, don't start with unnecessary things like, "welcome to this video".

        Obviously, the script should be related to the subject of the video.
        
        YOU MUST NOT EXCEED THE {sentence_length} SENTENCES LIMIT. MAKE SURE THE {sentence_length} SENTENCES ARE SHORT.
        YOU MUST NOT INCLUDE ANY TYPE OF MARKDOWN OR FORMATTING IN THE SCRIPT, NEVER USE A TITLE.
        YOU MUST WRITE THE SCRIPT IN THE LANGUAGE SPECIFIED IN [LANGUAGE].
        ONLY RETURN THE RAW CONTENT OF THE SCRIPT. DO NOT INCLUDE "VOICEOVER", "NARRATOR" OR SIMILAR INDICATORS OF WHAT SHOULD BE SPOKEN AT THE BEGINNING OF EACH PARAGRAPH OR LINE. YOU MUST NOT MENTION THE PROMPT, OR ANYTHING ABOUT THE SCRIPT ITSELF. ALSO, NEVER TALK ABOUT THE AMOUNT OF PARAGRAPHS OR LINES. JUST WRITE THE SCRIPT
        
        Subject: {self.subject}
        Language: {self.language}
        """
        completion = self.generate_response(prompt)

        # Apply regex to remove *
        completion = re.sub(r"\*", "", completion)

        if not completion:
            error("The generated script is empty.")
            return ""

        if len(completion) > 5000:
            if get_verbose():
                warning("Generated Script is too long. Retrying...")
            return self.generate_script()

        self.script = completion
        return completion

    def generate_metadata(self) -> dict:
        """
        Generates Video metadata for the to-be-uploaded YouTube Short (Title, Description).

        Returns:
            metadata (dict): The generated metadata.
        """
        title = self.generate_response(
            f"Please generate a YouTube Video Title for the following subject, including hashtags: {self.subject}. Only return the title, nothing else. Limit the title under 100 characters."
        )

        if len(title) > 100:
            if get_verbose():
                warning("Generated Title is too long. Retrying...")
            return self.generate_metadata()

        description = self.generate_response(
            f"Please generate a YouTube Video Description for the following script: {self.script}. Only return the description, nothing else."
        )

        self.metadata = {"title": title, "description": description}
        return self.metadata

    def generate_prompts(self) -> List[str]:
        """
        Generates stock video search keywords based on the script.
        """
        prompt = f"""
        Generate a list of 4 search terms for stock video clips, depending on the subject and the script of a video.
        Subject: {self.subject}
        Script: {self.script}

        Each search term must consist of 1-3 simple English keywords (e.g., "nature forest", "city rain", "office coding").
        Do not use abstract or complex prompts. Keep them simple so a stock footage site can find them.

        YOU MUST ONLY RETURN A JSON-ARRAY OF STRINGS.
        YOU MUST NOT RETURN ANYTHING ELSE.
        
        Example:
        ["nature river", "city traffic", "meditation relax"]
        """
        completion = (
            str(self.generate_response(prompt))
            .replace("```json", "")
            .replace("```", "")
            .strip()
        )

        image_prompts = []
        try:
            image_prompts = json.loads(completion)
        except Exception:
            r = re.compile(r"\[.*\]", re.DOTALL)
            match = r.search(completion)
            if match:
                try:
                    image_prompts = json.loads(match.group(0))
                except Exception:
                    image_prompts = [self.niche] * 4
            else:
                image_prompts = [self.niche] * 4

        self.image_prompts = image_prompts
        success(f"Generated search terms: {self.image_prompts}")
        return image_prompts

    def download_pixabay_video(self, query: str) -> str:
        """
        Searches and downloads a video clip from Pixabay for the given query.
        """
        api_key = get_pixabay_api_key()
        if not api_key:
            warning("PIXABAY_API_KEY is not set. Cannot download video clip.")
            return ""

        import urllib.parse
        encoded_query = urllib.parse.quote(query)
        url = f"https://pixabay.com/api/videos/?key={api_key}&q={encoded_query}&per_page=3&video_type=film"
        
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            data = response.json()
            hits = data.get("hits", [])
            if not hits:
                fallback = urllib.parse.quote(self.niche)
                url_fallback = f"https://pixabay.com/api/videos/?key={api_key}&q={fallback}&per_page=3"
                response = requests.get(url_fallback, timeout=30)
                hits = response.json().get("hits", [])
                
            if hits:
                video_hit = hits[0]
                videos_map = video_hit.get("videos", {})
                
                video_url = None
                for size in ["medium", "small", "large", "tiny"]:
                    if size in videos_map and videos_map[size].get("url"):
                        video_url = videos_map[size]["url"]
                        break
                
                if video_url:
                    video_data = requests.get(video_url, timeout=60).content
                    video_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".mp4")
                    with open(video_path, "wb") as f:
                        f.write(video_data)
                    
                    self.images.append(video_path)
                    info(f"Downloaded Pixabay video for '{query}' to {video_path}")
                    return video_path
            
            warning(f"No Pixabay videos found for query '{query}'")
            return ""
        except Exception as e:
            warning(f"Failed to download Pixabay video for '{query}': {e}")
            return ""

    def generate_image(self, prompt: str) -> str:
        """
        Stubs the original generate_image method to download Pixabay video instead.
        """
        return self.download_pixabay_video(prompt)

    def generate_script_to_speech(self, tts_instance: TTS) -> str:
        """
        Converts the generated script into Speech using KittenTTS and returns the path to the wav file.

        Args:
            tts_instance (tts): Instance of TTS Class.

        Returns:
            path_to_wav (str): Path to generated audio (WAV Format).
        """
        path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".wav")

        # Clean script, keep Arabic characters and common punctuation
        self.script = re.sub(r"[^\w\s.?!،؟]", "", self.script)

        tts_instance.synthesize(self.script, path)

        self.tts_path = path

        if get_verbose():
            info(f' => Wrote TTS to "{path}"')

        return path

    def add_video(self, video: dict) -> None:
        """
        Adds a video to the cache.

        Args:
            video (dict): The video to add

        Returns:
            None
        """
        videos = self.get_videos()
        videos.append(video)

        cache = get_youtube_cache_path()

        with open(cache, "r") as file:
            previous_json = json.loads(file.read())

            # Find our account
            accounts = previous_json["accounts"]
            for account in accounts:
                if account["id"] == self._account_uuid:
                    account["videos"].append(video)

            # Commit changes
            with open(cache, "w") as f:
                f.write(json.dumps(previous_json))

    def generate_subtitles(self, audio_path: str) -> str:
        """
        Generates subtitles for the audio. Fallback to script text segmenter if language is Arabic.
        """
        if "arab" in str(self.language).lower():
            return self.generate_subtitles_from_text_fallback(audio_path)

        provider = str(get_stt_provider() or "local_whisper").lower()

        try:
            if provider == "local_whisper":
                return self.generate_subtitles_local_whisper(audio_path)
            if provider == "third_party_assemblyai":
                return self.generate_subtitles_assemblyai(audio_path)
        except Exception as e:
            warning(f"STT Provider failed: {e}. Using script-based subtitle fallback.")
            
        return self.generate_subtitles_from_text_fallback(audio_path)

    def generate_subtitles_from_text_fallback(self, audio_path: str) -> str:
        """
        Fallback generator that slices the original script text based on audio duration.
        Ensures Arabic text always renders properly as subtitles.
        """
        try:
            audio_clip = AudioFileClip(audio_path)
            duration = audio_clip.duration
            audio_clip.close()
        except Exception:
            duration = 30.0

        # تقسيم النص العربي بناءً على الفواصل والنقاط
        words = [w for w in re.split(r'[\s]+', self.script) if w.strip()]
        
        # تجميع كل 3 إلى 5 كلمات في سطر واحد لتظهر بشكل مريح للعين
        chunk_size = 4
        chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
        
        if not chunks:
            chunks = [self.script]

        time_per_chunk = duration / len(chunks)
        lines = []

        for idx, text in enumerate(chunks, start=1):
            start_sec = (idx - 1) * time_per_chunk
            end_sec = idx * time_per_chunk
            
            start = self._format_srt_timestamp(start_sec)
            end = self._format_srt_timestamp(end_sec)

            lines.append(str(idx))
            lines.append(f"{start} --> {end}")
            lines.append(text)
            lines.append("")

        subtitles = "\n".join(lines)
        srt_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".srt")
        with open(srt_path, "w", encoding="utf-8") as file:
            file.write(subtitles)

        return srt_path

    def generate_subtitles_assemblyai(self, audio_path: str) -> str:
        """
        Generates subtitles using AssemblyAI.
        """
        aai.settings.api_key = get_assemblyai_api_key()
        config = aai.TranscriptionConfig()
        transcriber = aai.Transcriber(config=config)
        transcript = transcriber.transcribe(audio_path)
        subtitles = transcript.export_subtitles_srt()

        srt_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".srt")

        with open(srt_path, "w", encoding="utf-8") as file:
            file.write(subtitles)

        return srt_path

    def _format_srt_timestamp(self, seconds: float) -> str:
        """
        Formats a timestamp in seconds to SRT format.
        """
        total_millis = max(0, int(round(seconds * 1000)))
        hours = total_millis // 3600000
        minutes = (total_millis % 3600000) // 60000
        secs = (total_millis % 60000) // 1000
        millis = total_millis % 1000
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    def generate_subtitles_local_whisper(self, audio_path: str) -> str:
        """
        Generates subtitles using local Whisper (faster-whisper).
        """
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            error(
                "Local STT selected but 'faster-whisper' is not installed. "
                "Install it or switch stt_provider to third_party_assemblyai."
            )
            raise

        model = WhisperModel(
            get_whisper_model(),
            device=get_whisper_device(),
            compute_type=get_whisper_compute_type(),
        )
        segments, _ = model.transcribe(audio_path, vad_filter=True)

        lines = []
        for idx, segment in enumerate(segments, start=1):
            start = self._format_srt_timestamp(segment.start)
            end = self._format_srt_timestamp(segment.end)
            text = str(segment.text).strip()

            if not text:
                continue

            lines.append(str(idx))
            lines.append(f"{start} --> {end}")
            lines.append(text)
            lines.append("")

        subtitles = "\n".join(lines)
        srt_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".srt")
        with open(srt_path, "w", encoding="utf-8") as file:
            file.write(subtitles)

        return srt_path

    def combine(self) -> str:
        """
        Combines everything into the final video with explicit RTL/Arabic layout fix.
        """
        combined_image_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".mp4")
        threads = get_threads()
        tts_clip = AudioFileClip(self.tts_path)
        max_duration = tts_clip.duration

        # --- دالة جينيريتور المعالجة (النسخة النهائية لحل مشكلة قص الحروف) ---
        def srt_text_generator(txt):
            if any("\u0600" <= c <= "\u06FF" for c in txt):
                
                # حذف التشكيل مهم جداً لأن ImageMagick يفشل في حسابه ويقص النص
                reshaper_conf = arabic_reshaper.ArabicReshaper(
                    configuration={
                        'delete_harakat': True, 
                        'support_ligatures': True,
                    }
                )
                
                # تقسيم النص برمجياً (3 كلمات في السطر ليكون أوضح في الشورتس)
                words = txt.split()
                lines = [" ".join(words[i:i + 3]) for i in range(0, len(words), 3)]
                
                reshaped_lines = []
                for line in lines:
                    reshaped_text = reshaper_conf.reshape(line)
                    bidi_text = get_display(reshaped_text)
                    # الخدعة الذهبية: إضافة 3 مسافات فارغة قبل وبعد النص 
                    # لإجبار ImageMagick على عدم قص أطراف الكلمة الأولى والأخيرة
                    reshaped_lines.append(f"   {bidi_text}   ")
                    
                txt = '\n'.join(reshaped_lines)
            
            return TextClip(
                txt,
                font=os.path.join(get_fonts_dir(), get_font()),
                fontsize=75, # تكبير الخط قليلاً ليكون مناسباً لـ 3 كلمات
                color="#FFFF00", 
                stroke_color="black",
                stroke_width=4,
                method="label", 
                align="center",
                bg_color="transparent" # ضمان عدم وجود خلفية تشوش النص
            )

        print(colored("[+] Combining videos with advanced Arabic layout fixes...", "blue"))

        clips = []
        if not self.images:
            fallback_clip = ColorClip(size=(1080, 1920), color=(0,0,0), duration=max_duration).set_fps(30)
            clips.append(fallback_clip)
        else:
            req_dur = max_duration / len(self.images)
            for video_path in self.images:
                try:
                    clip = VideoFileClip(video_path)
                    if clip.duration >= req_dur:
                        start_time = max(0, (clip.duration - req_dur) / 2)
                        clip = clip.subclip(start_time, start_time + req_dur)
                    else:
                        clip = loop(clip, duration=req_dur)
                    
                    clip = clip.set_duration(req_dur)
                    clip = clip.set_fps(30)

                    w, h = clip.w, clip.h
                    if round((w / h), 4) < 0.5625:
                        clip = crop(
                            clip,
                            width=w,
                            height=round(w / 0.5625),
                            x_center=w / 2,
                            y_center=h / 2,
                        )
                    else:
                        clip = crop(
                            clip,
                            width=round(0.5625 * h),
                            height=h,
                            x_center=w / 2,
                            y_center=h / 2,
                        )
                    clip = clip.resize((1080, 1920))
                    clips.append(clip)
                except Exception as ex:
                    warning(f"Error processing video clip {video_path}: {ex}")
                    clips.append(ColorClip(size=(1080, 1920), color=(0,0,0), duration=req_dur).set_fps(30))

        final_clip = concatenate_videoclips(clips)
        final_clip = final_clip.set_fps(30)
        random_song = choose_random_song()

        subtitles = None
        try:
            subtitles_path = self.generate_subtitles(self.tts_path)
            equalize_subtitles(subtitles_path, 10)
            subtitles = SubtitlesClip(subtitles_path, srt_text_generator)
            
            # رفع النص قليلاً ليتوسط الشاشة بشكل أفضل
            subtitles = subtitles.set_position(("center", 1100)) 
        except Exception as e:
            warning(f"Failed to generate subtitles, continuing without subtitles: {e}")

        random_song_clip = None
        if random_song:
            try:
                random_song_clip = AudioFileClip(random_song).set_fps(44100)
                random_song_clip = random_song_clip.volumex(0.15) 
                comp_audio = CompositeAudioClip([tts_clip.set_fps(44100), random_song_clip])
            except Exception as e:
                warning(f"Failed to load background music: {e}")
                comp_audio = CompositeAudioClip([tts_clip.set_fps(44100)])
        else:
            comp_audio = CompositeAudioClip([tts_clip.set_fps(44100)])

        final_clip = final_clip.set_audio(comp_audio)
        final_clip = final_clip.set_duration(tts_clip.duration)

        if subtitles is not None:
            final_clip = CompositeVideoClip([final_clip, subtitles])

        final_clip.write_videofile(combined_image_path, threads=threads)

        success(f'Wrote Video to "{combined_image_path}"')

        for c in clips:
            try:
                c.close()
            except Exception:
                pass
        try:
            tts_clip.close()
        except Exception:
            pass
        if random_song_clip is not None:
            try:
                random_song_clip.close()
            except Exception:
                pass
        if subtitles is not None:
            try:
                subtitles.close()
            except Exception:
                pass

        return combined_image_path
    def generate_video(self, tts_instance: TTS) -> str:
        """
        Generates a YouTube Short based on the provided niche and language.
        """
        self.generate_topic()
        self.generate_script()
        self.generate_metadata()
        self.generate_prompts()

        for prompt in self.image_prompts:
            self.generate_image(prompt)

        self.generate_script_to_speech(tts_instance)
        path = self.combine()

        if get_verbose():
            info(f" => Generated Video: {path}")

        self.video_path = os.path.abspath(path)
        return path

    def get_channel_id(self) -> str:
        """
        Gets the Channel ID of the YouTube Account.
        """
        try:
            from googleapiclient.discovery import build
            from google.oauth2.credentials import Credentials
            token_path = os.path.join(ROOT_DIR, "token.json")
            if os.path.exists(token_path):
                creds = Credentials.from_authorized_user_file(token_path)
                youtube_client = build('youtube', 'v3', credentials=creds)
                channels_response = youtube_client.channels().list(mine=True, part='id').execute()
                if channels_response.get('items'):
                    self.channel_id = channels_response['items'][0]['id']
                    return self.channel_id
        except Exception as e:
            warning(f"Failed to fetch channel ID via API: {e}")
        return "UnknownChannelID"

    def upload_video(self) -> bool:
        """
        Uploads the video to YouTube using YouTube Data API v3.
        """
        verbose = get_verbose()
        try:
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaFileUpload
            from google.oauth2.credentials import Credentials
            
            if verbose:
                info("Loading YouTube API credentials from token.json...")
            
            token_path = os.path.join(ROOT_DIR, "token.json")
            if not os.path.exists(token_path):
                error("token.json file not found. Please run the scripts/authenticate_youtube.py script first.")
                return False
                
            creds = Credentials.from_authorized_user_file(token_path)
            if creds and creds.expired and creds.refresh_token:
                from google.auth.transport.requests import Request
                if verbose:
                    info("Refreshing YouTube API access token...")
                creds.refresh(Request())
                with open(token_path, "w") as token_file:
                    token_file.write(creds.to_json())

            youtube_client = build('youtube', 'v3', credentials=creds)
            
            if verbose:
                info("Fetching channel information...")
            channels_response = youtube_client.channels().list(mine=True, part='snippet').execute()
            channel_name = "Unknown Channel"
            if channels_response.get('items'):
                channel_name = channels_response['items'][0]['snippet']['title']
                success(f"Authenticated successfully as YouTube channel: {channel_name}")
            
            title = self.metadata.get("title", f"Short - {self.subject}")
            description = self.metadata.get("description", f"Generated Short about {self.subject}")
            
            if len(title) > 100:
                title = title[:97] + "..."

            body = {
                'snippet': {
                    'title': title,
                    'description': description,
                    'tags': ['shorts', self.niche],
                    'categoryId': '22'
                },
                'status': {
                    'privacyStatus': 'public',
                    'selfDeclaredMadeForKids': False
                }
            }

            if verbose:
                info(f"Uploading video file: {self.video_path}")
                
            media = MediaFileUpload(
                self.video_path,
                chunksize=-1,
                resumable=True,
                mimetype='video/mp4'
            )
            
            request = youtube_client.videos().insert(
                part='snippet,status',
                body=body,
                media_body=media
            )
            
            response = None
            while response is None:
                status, response = request.next_chunk()
                if status and verbose:
                    info(f"Upload progress: {int(status.progress() * 100)}%")
            
            video_id = response.get('id')
            if not video_id:
                warning("Upload succeeded but no video ID returned.")
                return False
                
            url = f"https://www.youtube.com/watch?v={video_id}"
            self.uploaded_video_url = url
            success(f"Video uploaded successfully! Watch it here: {url}")
            
            self.add_video(
                {
                    "title": title,
                    "description": description,
                    "url": url,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            return True
        except Exception as e:
            error(f"Failed to upload video via YouTube Data API v3: {e}")
            return False

    def get_videos(self) -> List[dict]:
        """
        Gets the uploaded videos from the YouTube Channel.
        """
        if not os.path.exists(get_youtube_cache_path()):
            with open(get_youtube_cache_path(), "w") as file:
                json.dump({"videos": []}, file, indent=4)
            return []

        videos = []
        with open(get_youtube_cache_path(), "r") as file:
            previous_json = json.loads(file.read())
            accounts = previous_json.get("accounts", [])
            for account in accounts:
                if account["id"] == self._account_uuid:
                    videos = account.get("videos", [])

        return videos
