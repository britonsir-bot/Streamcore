package com.streamcore.app

import android.os.Bundle
import android.content.Intent
import android.net.Uri
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.graphics.Color
import coil.compose.AsyncImage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.common.MediaItem
import androidx.media3.ui.PlayerView
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.Alignment
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Search

data class SearchVideo(
    val id: String, val title: String, val source: String,
    val thumbnail: String?, val kind: String, val webUrl: String?, val pathId: Int?
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { StreamCoreClient() }
    }
}

private suspend fun searchServer(base: String, query: String, source: String): List<SearchVideo> = withContext(Dispatchers.IO) {
    val endpoint = base.trimEnd('/') + "/api/search?q=" +
        java.net.URLEncoder.encode(query, "UTF-8") + "&source=" + source
    val connection = (URL(endpoint).openConnection() as HttpURLConnection).apply {
        connectTimeout = 10000
        readTimeout = 45000
        requestMethod = "GET"
    }
    try {
        val body = connection.inputStream.bufferedReader().use { it.readText() }
        val results = JSONObject(body).optJSONObject("data")?.optJSONArray("results") ?: JSONArray()
        buildList {
            for (i in 0 until results.length()) {
                val item = results.getJSONObject(i)
                add(SearchVideo(
                    id = item.optString("id"),
                    title = item.optString("title", "Untitled"),
                    source = item.optString("source"),
                    thumbnail = item.optString("thumbnail").takeIf { it.isNotBlank() && it != "null" },
                    kind = item.optString("kind"),
                    webUrl = item.optString("web_url").takeIf { it.startsWith("http") },
                    pathId = if (item.has("path_id")) item.optInt("path_id") else null
                ))
            }
        }
    } finally { connection.disconnect() }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StreamCoreClient() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var server by remember { mutableStateOf("http://192.168.1.10:8765") }
    var query by remember { mutableStateOf("") }
    var source by remember { mutableStateOf("all") }
    var results by remember { mutableStateOf<List<SearchVideo>>(emptyList()) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var playing by remember { mutableStateOf<SearchVideo?>(null) }

    MaterialTheme(colorScheme = darkColorScheme(
        primary = Color(0xFFE5B95C), background = Color(0xFF101318),
        surface = Color(0xFF191D24), onSurface = Color(0xFFF1F3F5)
    )) {
        if (playing != null) {
            val item = playing!!
            Column(Modifier.fillMaxSize()) {
                TopAppBar(title = { Text(item.title, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                    navigationIcon = { IconButton(onClick = { playing = null }) { Icon(Icons.Default.ArrowBack, "Back") } })
                if (item.kind == "local" && item.pathId != null) {
                    LocalStreamPlayer(server.trimEnd('/') + "/api/media/${item.pathId}/file")
                } else {
                    Text("This result is available from its source.", Modifier.padding(20.dp))
                    Button(onClick = { item.webUrl?.let { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(it))) } }, Modifier.padding(20.dp)) { Text("Open source") }
                }
            }
        } else {
            Scaffold(topBar = {
                TopAppBar(title = { Column {
                    Text("STREAMCORE", fontWeight = FontWeight.Bold, letterSpacing = 2.sp)
                    Text("Connected media discovery", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                } })
            }) { padding ->
                Column(Modifier.fillMaxSize().padding(padding).padding(horizontal = 14.dp)) {
                    OutlinedTextField(value = server, onValueChange = { server = it },
                        label = { Text("Windows server address") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(value = query, onValueChange = { query = it },
                        label = { Text("Search web, videos, images, news and media") }, singleLine = true,
                        trailingIcon = { IconButton(onClick = {
                            if (query.isNotBlank()) scope.launch {
                                loading = true; error = null
                                try { results = searchServer(server, query, source) }
                                catch (e: Exception) { error = e.message ?: "Unable to contact server" }
                                finally { loading = false }
                            }
                        }) { Icon(Icons.Default.Search, "Search") } }, modifier = Modifier.fillMaxWidth())
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 8.dp)) {
                        listOf("all" to "All", "library" to "Library", "web" to "Web",
                            "youtube" to "YouTube", "video" to "Videos", "image" to "Images", "news" to "News").forEach { option ->
                            FilterChip(selected = source == option.first, onClick = { source = option.first },
                                label = { Text(option.second) })
                        }
                    }
                    Button(enabled = !loading && query.isNotBlank(), onClick = {
                        scope.launch {
                            loading = true; error = null
                            try { results = searchServer(server, query, source) }
                            catch (e: Exception) { error = e.message ?: "Unable to contact server" }
                            finally { loading = false }
                        }
                    }, modifier = Modifier.fillMaxWidth()) { Text(if (loading) "Searching" else "Search") }
                    error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(8.dp)) }
                    if (results.isEmpty() && !loading) {
                        Text("Connect to your Windows StreamCore server, then search. Enter the PC's LAN IP address above.", color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(12.dp))
                    }
                    LazyVerticalGrid(columns = GridCells.Adaptive(minSize = 150.dp),
                        contentPadding = PaddingValues(bottom = 20.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        items(results) { video ->
                            Card(shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth().clickable { playing = video }) {
                                Column {
                                    AsyncImage(model = video.thumbnail, contentDescription = video.title,
                                        contentScale = ContentScale.Crop, modifier = Modifier.fillMaxWidth().height(108.dp))
                                    Column(Modifier.padding(10.dp)) {
                                        Text(video.title, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                        Text(video.source, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp, maxLines = 1)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun LocalStreamPlayer(url: String) {
    val context = LocalContext.current
    val player = remember(url) { ExoPlayer.Builder(context).build().apply { setMediaItem(MediaItem.fromUri(url)); prepare(); playWhenReady = true } }
    DisposableEffect(player) { onDispose { player.release() } }
    AndroidView(factory = { PlayerView(it).apply { this.player = player } }, modifier = Modifier.fillMaxWidth().height(250.dp))
}
