package com.streamcore.admin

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

class AdminActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                var server by remember { mutableStateOf("http://100.x.y.z:8765") }
                var token by remember { mutableStateOf("") }
                var result by remember { mutableStateOf("Admin access is required. Sign in with a paired administrator account.") }
                val scope = rememberCoroutineScope()
                Column(Modifier.fillMaxSize().padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("STREAMCORE ADMIN", style = MaterialTheme.typography.headlineSmall)
                    OutlinedTextField(server, { server = it }, label = { Text("Private server URL") })
                    OutlinedTextField(token, { token = it }, label = { Text("Admin access token") })
                    Button(onClick = { scope.launch {
                        result = try { StreamCoreApi(server).adminDevices(token).toString(2) }
                        catch (e: Exception) { e.message ?: "Admin API request failed" }
                    } }) { Text("Load registered devices") }
                    Text(result)
                }
            }
        }
    }
}
