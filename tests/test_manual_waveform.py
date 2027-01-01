"""Synthetic manual waveform API and local FFmpeg smoke; no source media."""
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

import numpy as np
from fastapi import HTTPException
from fastapi.testclient import TestClient

from aegisub_ai.backend.api import create_app
from aegisub_ai.backend import manual_waveform as wf
from aegisub_ai.workspace_guard import PROJECT

KEY="test-waveform-key-012345678901234"
HEADERS={"X-Aegisub-Key":KEY,"Content-Type":"application/octet-stream"}
URL="/api/v1/manual/waveform?extension=wav"


def pcm_fixture():
    # Two exact 10-ms blocks and one partial block; no musical material.
    return np.asarray([16384]*160+[-32768]*160+[8192]*31,dtype="<i2").tobytes()


def wave_fixture():
    out=io.BytesIO()
    with wave.open(out,"wb") as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000);f.writeframes(pcm_fixture())
    return out.getvalue()


class WaveformUnitTests(unittest.TestCase):
    def test_exact_peak_clock_and_negative_full_scale(self):
        result=wf.sample_peaks(pcm_fixture())
        self.assertEqual(result,dict(duration_cs=3,step_cs=1,peaks=[.5,1.,.25],sample_rate=16000))
        self.assertEqual(wf.sample_peaks(b"\0\0"*160)["peaks"],[0.])
        with self.assertRaises(HTTPException) as exc:wf.sample_peaks(b"x")
        self.assertEqual(exc.exception.status_code,422)
        with patch.object(wf,"MAX_SAMPLES",160),self.assertRaises(HTTPException) as exc:
            wf.sample_peaks(pcm_fixture())
        self.assertEqual(exc.exception.status_code,413)

    def test_local_only_safe_fixed_argv(self):
        for ext in ("mp4",".MP4","wav","webm","mkv","mka","opus","flac"):
            _,demuxer=wf.format_for(ext)
            cmd=wf.decoder_command(Path("fixture."+ext.lstrip(".")),demuxer,"ffmpeg")
            self.assertEqual(cmd[cmd.index("-protocol_whitelist")+1],"file,pipe")
            self.assertEqual(cmd[cmd.index("-format_whitelist")+1],demuxer)
            self.assertEqual(cmd[cmd.index("-map")+1],"0:a:0")
            self.assertEqual(cmd[-1],"pipe:1")
            self.assertIn("-fs",cmd)
            if demuxer=="mov":
                self.assertEqual(cmd[cmd.index("-enable_drefs")+1],"0")
                self.assertEqual(cmd[cmd.index("-use_absolute_path")+1],"0")
        for ext in ("https://evil","../mp4","m3u8","concat","mp4;other",""):
            with self.assertRaises(HTTPException):wf.format_for(ext)

    def test_ffmpeg_failure_timeout_and_missing(self):
        for side,status in ((OSError("PRIVATE PATH"),503),(subprocess.TimeoutExpired("ffmpeg",1),504)):
            with patch.object(wf,"ffmpeg_executable",return_value="ffmpeg"), \
                 patch.object(wf.subprocess,"run",side_effect=side),self.assertRaises(HTTPException) as exc:
                wf.decode(Path("fixture.wav"),"wav")
            self.assertEqual(exc.exception.status_code,status)
            self.assertNotIn("PRIVATE",str(exc.exception.detail))
        with patch.object(wf,"ffmpeg_executable",return_value="ffmpeg"), \
             patch.object(wf.subprocess,"run",return_value=subprocess.CompletedProcess([],1,b"")) as spy, \
             self.assertRaises(HTTPException) as exc:
            wf.decode(Path("fixture.wav"),"wav")
        self.assertEqual(exc.exception.status_code,422)
        self.assertFalse(spy.call_args.kwargs["shell"])
        self.assertEqual(spy.call_args.kwargs["timeout"],wf.DECODE_TIMEOUT)


class WaveformRouteTests(unittest.TestCase):
    def setUp(self):
        root=PROJECT/"outputs"
        root.mkdir(exist_ok=True)
        self.temp=TemporaryDirectory(prefix="waveform-test-",dir=root)
        self.root=Path(self.temp.name)
        self.patch=patch.object(wf,"PROJECT",self.root)
        self.patch.start()
        self.app=create_app(self.root/"service",KEY,start_worker=False)
        self.client=TestClient(self.app,base_url="http://localhost")

    def tearDown(self):
        self.client.close()
        self.patch.stop()
        self.temp.cleanup()

    def assert_empty(self):
        folder=self.root/"outputs"/"manual-waveform"
        if folder.exists():self.assertEqual(list(folder.iterdir()),[])
        self.assertEqual(len(self.app.state.store.list()),0)

    def test_auth_and_type_guards(self):
        with patch.object(wf,"decode",side_effect=AssertionError("must not decode")):
            self.assertEqual(self.client.post(URL,content=b"x").status_code,401)
            self.assertEqual(self.client.post(URL,headers={**HEADERS,"Host":"evil.example"},content=b"x").status_code,400)
            self.assertEqual(self.client.post(URL,headers={**HEADERS,"Content-Type":"text/plain"},content=b"x").status_code,415)
            self.assertEqual(self.client.post(URL.replace("extension=wav","extension=exe"),headers=HEADERS,content=b"x").status_code,422)
            self.assertEqual(self.client.post(URL,headers=HEADERS,content=b"").status_code,422)
            self.assertEqual(self.client.post(URL,headers={**HEADERS,"Content-Length":str(wf.MAX_UPLOAD+1)},content=b"x").status_code,413)
        self.assert_empty()

    def test_upload_bytes_are_ephemeral_and_jobs_untouched(self):
        seen=[]
        def decode(path,demuxer):
            self.assertEqual(demuxer,"wav")
            self.assertEqual(path.name,"media.wav")
            self.assertTrue(path.is_relative_to(self.root/"outputs"/"manual-waveform"))
            self.assertEqual(path.read_bytes(),b"synthetic")
            seen.append(path)
            return wf.sample_peaks(pcm_fixture())
        with patch.object(wf,"decode",side_effect=decode):
            r=self.client.post(URL,headers=HEADERS,content=b"synthetic")
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["peaks"],[.5,1.,.25])
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertFalse(seen[0].exists());self.assert_empty()

    def test_chunked_upload_cap_and_failure_cleanup(self):
        with patch.object(wf,"MAX_UPLOAD",5),patch.object(wf,"decode",side_effect=AssertionError("too big")):
            r=self.client.post(URL,headers=HEADERS,content=iter([b"123",b"456"]))
        self.assertEqual(r.status_code,413,r.text);self.assert_empty()
        paths=[]
        def fail(path,demuxer):
            paths.append(path)
            raise HTTPException(422,"Synthetic decoder failure")
        with patch.object(wf,"decode",side_effect=fail):
            r=self.client.post(URL,headers=HEADERS,content=b"bad media")
        self.assertEqual(r.status_code,422)
        self.assertFalse(paths[0].exists());self.assert_empty()
        with patch.object(wf,"decode",return_value=wf.sample_peaks(pcm_fixture())):
            self.assertEqual(self.client.post(URL,headers=HEADERS,content=b"x").status_code,200)

    def test_one_request_at_a_time_and_storage_guard(self):
        self.assertTrue(wf.BUSY.acquire(blocking=False))
        try:
            self.assertEqual(self.client.post(URL,headers=HEADERS,content=b"busy").status_code,409)
        finally:wf.BUSY.release()
        with patch.object(wf.shutil,"disk_usage",return_value=wf.shutil._ntuple_diskusage(10,10,0)), \
             patch.object(wf,"decode",side_effect=AssertionError("must not decode")):
            self.assertEqual(self.client.post(URL,headers=HEADERS,content=b"x").status_code,507)
        self.assert_empty()

    def test_real_local_wav_and_mp4_with_audio(self):
        try: ff=wf.ffmpeg_executable()
        except HTTPException:self.skipTest("offline FFmpeg unavailable")
        r=self.client.post(URL,headers=HEADERS,content=wave_fixture())
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["peaks"],[.5,1.,.25])
        # Small synthetic video container and test tone, never a user media file.
        video=self.root/"tiny.mp4"
        proc=subprocess.run([ff,"-hide_banner","-loglevel","error","-nostdin","-y",
            "-f","lavfi","-i","color=c=black:s=32x32:r=10:d=0.3",
            "-f","lavfi","-i","sine=frequency=600:sample_rate=16000:duration=0.3",
            "-c:v","mpeg4","-c:a","aac","-shortest",str(video)],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
        if proc.returncode:self.skipTest("FFmpeg fixture encoding codecs unavailable")
        r=self.client.post(URL.replace("extension=wav","extension=mp4"),headers=HEADERS,content=video.read_bytes())
        self.assertEqual(r.status_code,200,r.text)
        obj=r.json();self.assertGreater(obj["duration_cs"],20)
        self.assertEqual(obj["duration_cs"],len(obj["peaks"]))
        self.assertTrue(any(.01<v<=1 for v in obj["peaks"]))
        self.assert_empty()

    def test_real_late_audio_preserves_absolute_video_clock(self):
        try: ff=wf.ffmpeg_executable()
        except HTTPException:self.skipTest("offline FFmpeg unavailable")
        # Video starts at zero; PCM tone starts at 250 ms, without AAC priming.
        # The leading audio gap is an actual timeline gap, not estimated peaks.
        video=self.root/"late-tone.mov"
        proc=subprocess.run([ff,"-hide_banner","-loglevel","error","-nostdin","-y",
            "-f","lavfi","-i","color=c=black:s=32x32:r=20:d=0.6",
            "-itsoffset","0.25","-f","lavfi","-i","sine=frequency=600:sample_rate=16000:duration=0.2",
            "-map","0:v:0","-map","1:a:0","-c:v","mpeg4","-c:a","pcm_s16le",str(video)],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
        if proc.returncode:self.skipTest("FFmpeg fixture encoding codecs unavailable")
        r=self.client.post(URL.replace("extension=wav","extension=mov"),headers=HEADERS,
                           content=video.read_bytes())
        self.assertEqual(r.status_code,200,r.text)
        obj=r.json();peaks=obj["peaks"]
        self.assertEqual(obj["duration_cs"],45)
        self.assertEqual(peaks[:25],[0.]*25)
        self.assertTrue(all(.1 < v < .15 for v in peaks[25:45]))
        self.assert_empty()

    def test_real_duration_limit_rejects_not_truncates(self):
        try:wf.ffmpeg_executable()
        except HTTPException:self.skipTest("offline FFmpeg unavailable")
        with patch.object(wf,"MAX_DURATION_CS",2),patch.object(wf,"MAX_SAMPLES",320):
            r=self.client.post(URL,headers=HEADERS,content=wave_fixture())
        self.assertEqual(r.status_code,413,r.text)
        self.assertNotIn("peaks",r.json());self.assert_empty()

    def test_real_invalid_media_never_returns_fake_peaks(self):
        try:wf.ffmpeg_executable()
        except HTTPException:self.skipTest("offline FFmpeg unavailable")
        r=self.client.post(URL,headers=HEADERS,content=b"not a WAV")
        self.assertEqual(r.status_code,422)
        self.assertNotIn("peaks",r.json());self.assert_empty()


if __name__=="__main__":
    unittest.main()
