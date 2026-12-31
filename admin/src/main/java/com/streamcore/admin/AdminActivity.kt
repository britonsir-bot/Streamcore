package com.streamcore.admin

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

private val AdminInk = Color(0xFF101214)
private val AdminPanel = Color(0xFF1A1D1F)
private val AdminGold = Color(0xFFD7B968)
private val AdminMuted = Color(0xFF9A9F9E)

class AdminActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(
                primary = AdminGold, onPrimary = AdminInk, background = AdminInk,
                surface = AdminPanel, onSurface = Color(0xFFF2F1ED), onSurfaceVariant = AdminMuted
            )) {
                var server by remember { mutableStateOf("http://100.x.y.z:8765") }
                var token by remember { mutableStateOf("") }
                var result by remember { mutableStateOf("Connect with an administrator token to inspect paired devices.") }
                var busy by remember { mutableStateOf(false) }
                val scope = rememberCoroutineScope()

                Surface(Modifier.fillMaxSize(), color = AdminInk) {
                    Column(
                        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),
                        verticalArrangement = Arrangement.spacedBy(18.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(42.dp).background(AdminGold, RoundedCornerShape(12.dp)), contentAlignment = Alignment.Center) {
                                Text("S", color = AdminInk, fontWeight = FontWeight.Black, fontSize = 24.sp)
                            }
                            Spacer(Modifier.width(12.dp))
                            Column {
                                Text("STREAMCORE", fontWeight = FontWeight.ExtraBold, letterSpacing = 2.sp, fontSize = 18.sp)
                                Text("ADMINISTRATION", color = AdminMuted, fontSize = 10.sp, letterSpacing = 1.5.sp)
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        Text("System control", fontSize = 32.sp, fontWeight = FontWeight.Bold)
                        Text("Manage access to your private StreamCore server.", color = AdminMuted, fontSize = 14.sp)
                        Card(colors = CardDefaults.cardColors(containerColor = AdminPanel), shape = RoundedCornerShape(18.dp)) {
                            Column(Modifier.fillMaxWidth().padding(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                                Text("ADMINISTRATOR ACCESS", color = AdminGold, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
                                OutlinedTextField(server, { server = it }, label = { Text("Server URL") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                                OutlinedTextField(token, { token = it }, label = { Text("Admin access token") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
                                Button(
                                    enabled = !busy && server.isNotBlank() && token.isNotBlank(),
                                    onClick = { scope.launch {
                                        busy = true
                                        result = try { StreamCoreApi(server.trim()).adminDevices(token.trim()).toString(2) }
                                        catch (e: Exception) { e.message ?: "Admin API request failed" }
                                        busy = false
                                    } },
                                    modifier = Modifier.fillMaxWidth().height(50.dp),
                                    shape = RoundedCornerShape(10.dp)
                                ) { Text(if (busy) "LOADING…" else "LOAD REGISTERED DEVICES", fontWeight = FontWeight.Bold, letterSpacing = 0.5.sp) }
                            }
                        }
                        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF171A1B)), shape = RoundedCornerShape(12.dp)) {
                            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("DEVICE REGISTRY", fontSize = 10.sp, color = AdminGold, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                                Text(result, fontSize = 12.sp, lineHeight = 18.sp, color = Color(0xFFD7D9D6))
                            }
                        }
                        Text("Administrator access is restricted to paired accounts with the admin role.", color = AdminMuted, fontSize = 11.sp)
                    }
                }
            }
        }
    }
}
