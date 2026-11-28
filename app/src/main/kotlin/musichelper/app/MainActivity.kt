package musichelper.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import musichelper.app.ui.HomeScreen
import musichelper.app.ui.MusicHelperTheme
import musichelper.app.ui.SongScreen

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) handleIntent(intent)

        setContent {
            MusicHelperTheme {
                val songs by vm.songs.collectAsState()
                val import by vm.import.collectAsState()
                val open by vm.openSong.collectAsState()
                val recorder by vm.recorder.collectAsState()

                val pickFile = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
                    uri?.let { vm.importFile(it) }
                }
                val micPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
                    if (ok) vm.startRecording()
                }

                val song = open
                if (song != null) {
                    BackHandler { vm.open(null) }
                    SongScreen(
                        song = song,
                        audio = vm.store.audioFile(song),
                        onBack = { vm.open(null) },
                        onUpdate = { vm.updateSong(it) },
                    )
                } else {
                    HomeScreen(
                        songs = songs,
                        import = import,
                        recorder = recorder,
                        onYouTube = vm::importYouTube,
                        onPickFile = { pickFile.launch(arrayOf("audio/*", "video/mp4", "video/webm")) },
                        onRecord = {
                            if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) ==
                                PackageManager.PERMISSION_GRANTED
                            ) vm.startRecording() else micPermission.launch(Manifest.permission.RECORD_AUDIO)
                        },
                        onStopRecording = vm::stopRecording,
                        onCancelRecording = vm::cancelRecording,
                        onCancelImport = vm::cancelImport,
                        onDismissError = vm::dismissError,
                        onOpen = { vm.open(it) },
                        onDelete = vm::delete,
                    )
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    /** Shared YouTube links (text) or shared audio files. */
    private fun handleIntent(intent: Intent?) {
        if (intent?.action != Intent.ACTION_SEND) return
        val text = intent.getStringExtra(Intent.EXTRA_TEXT)
        val stream = IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)
        when {
            text != null -> { vm.open(null); vm.importYouTube(text) }
            stream != null -> { vm.open(null); vm.importFile(stream) }
        }
    }
}
