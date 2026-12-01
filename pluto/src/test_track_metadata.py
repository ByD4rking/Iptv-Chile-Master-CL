import unittest

from health import parse_master_tracks


class HlsTrackMetadataTests(unittest.TestCase):
    def test_detects_audio_subtitles_and_closed_captions(self):
        master = """#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Español latino, AAC",LANGUAGE="es-419",DEFAULT=YES,AUTOSELECT=YES,URI="audio/es.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="English",LANGUAGE="en",DEFAULT=NO,AUTOSELECT=YES,URI="audio/en.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="Español",LANGUAGE="es-ES",DEFAULT=NO,AUTOSELECT=YES,FORCED=NO,URI="subs/es.m3u8"
#EXT-X-MEDIA:TYPE=CLOSED-CAPTIONS,GROUP-ID="cc",NAME="CC1",LANGUAGE="en",INSTREAM-ID="CC1"
#EXT-X-STREAM-INF:BANDWIDTH=2000000,AUDIO="audio",SUBTITLES="subs"
video.m3u8
"""
        tracks = parse_master_tracks(master)
        self.assertEqual(len(tracks["audio_tracks"]), 2)
        self.assertEqual(tracks["audio_tracks"][0]["language_class"], "español latino")
        self.assertEqual(tracks["audio_tracks"][0]["name"], "Español latino, AAC")
        self.assertTrue(tracks["audio_tracks"][0]["default"])
        self.assertTrue(tracks["audio_tracks"][0]["uri_declared"])
        self.assertEqual(len(tracks["subtitle_tracks"]), 1)
        self.assertEqual(tracks["subtitle_tracks"][0]["language_class"], "español de España")
        self.assertEqual(len(tracks["closed_caption_tracks"]), 1)
        self.assertNotIn("uri", tracks["audio_tracks"][0])

    def test_no_alternate_tracks_is_reported_as_empty_not_inferred_language(self):
        tracks = parse_master_tracks("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=100000\nvideo.m3u8\n")
        self.assertEqual(tracks, {
            "audio_tracks": [],
            "subtitle_tracks": [],
            "closed_caption_tracks": [],
        })


if __name__ == "__main__":
    unittest.main()
