package com.streamcore.player

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.streamcore.shared.StreamCoreApi
import kotlinx.coroutines.launch

private val Ink = Color(0xFF101214)
private val Panel = Color(0xFF1A1D1F)
private val Gold = Color(0xFFD7B968)
private val Muted = Color(0xFF9A9F9E)

class PlayerActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(
                primary = Gold, onPrimary = Ink, background = Ink, surface = Panel,
                onSurface = Color(0xFFF2F1ED), onSurfaceVariant = Muted
            )) {
                var server by remember { mutableStateOf("http://100.x.y.z:8765") }
                var user by remember { mutableStateOf("") }
                var password by remember { mutableStateOf("") }
                var device by remember { mutableStateOf("android-player-device") }
                var status by remember { mutableStateOf("Enter your server details to connect securely over your private network.") }
                var busy by remember { mutableStateOf(false) }
                val scope = rememberCoroutineScope()

                Surface(Modifier.fillMaxSize(), color = Ink) {
                    Column(
                        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 24.dp, vertical = 28.dp),
                        verticalArrangement = Arrangement.spacedBy(18.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(42.dp).background(Gold, RoundedCornerShape(12.dp)), contentAlignment = Alignment.Center) {
                                Text("S", color = Ink, fontWeight = FontWeight.Black, fontSize = 24.sp)
                            }
                            Spacer(Modifier.width(12.dp))
                            Column {
                                Text("STREAMCORE", fontWeight = FontWeight.ExtraBold, letterSpacing = 2.sp, fontSize = 18.sp)
                                Text("PLAYER • PRIVATE MEDIA", color = Muted, fontSize = 10.sp, letterSpacing = 1.5.sp)
                            }
                        }
                        Spacer(Modifier.height(14.dp))
                        Text("Your media,\nyour network.", fontSize = 34.sp, lineHeight = 39.sp, fontWeight = FontWeight.Bold)
                        Text("Connect to your Windows StreamCore server to access your personal library.", color = Muted, fontSize = 14.sp)
                        Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                            Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                                Text("SERVER CONNECTION", color = Gold, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
                                OutlinedTextField(server, { server = it }, label = { Text("Server URL") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                                OutlinedTextField(user, { user = it }, label = { Text("Username") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                                OutlinedTextField(password, { password = it }, label = { Text("Password") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
                                OutlinedTextField(device, { device = it }, label = { Text("Paired device ID") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                                Button(
                                    enabled = !busy && server.isNotBlank() && user.isNotBlank() && password.isNotBlank(),
                                    onClick = { scope.launch {
                                        busy = true
                                        status = try {
                                            val result = StreamCoreApi(server.trim()).login(user.trim(), password, device.trim())
                                            val data = result.optJSONObject("data") ?: result
                                            "Signed in successfully. Role: " + data.optString("role", "player")
                                        } catch (e: Exception) { e.message ?: "Login failed" }
                                        busy = false
                                    } },
                                    modifier = Modifier.fillMaxWidth().height(50.dp),
                                    shape = RoundedCornerShape(10.dp)
                                ) { Text(if (busy) "CONNECTING…" else "CONNECT TO SERVER", fontWeight = FontWeight.Bold, letterSpacing = 0.7.sp) }
                            }
                        }
                        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF171A1B)), shape = RoundedCornerShape(12.dp)) {
                            Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.Top) {
                                Text("●", color = Gold)
                                Spacer(Modifier.width(10.dp))
                                Column {
                                    Text("CONNECTION STATUS", fontSize = 10.sp, color = Muted, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                                    Spacer(Modifier.height(5.dp))
                                    Text(status, fontSize = 13.sp, lineHeight = 19.sp)
                                }
                            }
                        }
                        Text("Remote access requires Tailscale to be connected on both devices.", color = Muted, fontSize = 11.sp)
                    }
                }
            }
        }
    }
}
