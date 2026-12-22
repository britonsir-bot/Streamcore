package com.streamcore.player

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.streamcore.shared.StreamCoreApi
import kotlinx.coroutines.launch

class PlayerActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                var server by remember { mutableStateOf("http://100.x.y.z:8765") }
                var user by remember { mutableStateOf("") }
                var password by remember { mutableStateOf("") }
                var device by remember { mutableStateOf("android-player-device") }
                var status by remember { mutableStateOf("Connect this phone to the self-hosted NetBird network, then sign in.") }
                val scope = rememberCoroutineScope()
                Column(Modifier.fillMaxSize().padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("STREAMCORE PLAYER", style = MaterialTheme.typography.headlineSmall)
                    OutlinedTextField(server, { server = it }, label = { Text("Private server URL") })
                    OutlinedTextField(user, { user = it }, label = { Text("Username") })
                    OutlinedTextField(password, { password = it }, label = { Text("Password") })
                    OutlinedTextField(device, { device = it }, label = { Text("Paired device ID") })
                    Button(onClick = { scope.launch {
                        status = try {
                            val result = StreamCoreApi(server).login(user, password, device)
                            val data = result.optJSONObject("data") ?: result
                            "Signed in. Role: " + data.optString("role", "player")
                        } catch (e: Exception) { e.message ?: "Login failed" }
                    } }) { Text("Sign in") }
                    Text(status)
                }
            }
        }
    }
}
