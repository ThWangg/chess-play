package com.vku.chess.network

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

data class UserProfile(
    val username: String,
    val displayName: String = username,
    val avatarB64: String = "",
    val bio: String = "",
    val elo: Int = 1200,
    val wins: Int = 0,
    val losses: Int = 0,
    val draws: Int = 0,
    val role: String = "player",
    val isBanned: Boolean = false
)

data class GameRecord(
    val whitePlayer: String,
    val blackPlayer: String,
    val winner: String,
    val termination: String,
    val mode: String,
    val createdAt: String
)

data class PlayersPage(
    val players: List<UserProfile>,
    val total: Int,
    val page: Int,
    val totalPages: Int
)

object AuthApi {
    private suspend fun postJson(urlStr: String, body: JSONObject): Pair<JSONObject?, String> =
        withContext(Dispatchers.IO) {
            try {
                val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 8000
                    readTimeout = 8000
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json")
                    setRequestProperty("ngrok-skip-browser-warning", "true")
                }
                conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
                val code = conn.responseCode
                val stream = if (code in 200..299) conn.inputStream else conn.errorStream
                val text = stream?.bufferedReader()?.readText() ?: ""
                val json = if (text.isNotEmpty()) JSONObject(text) else JSONObject()
                if (code in 200..299) json to ""
                else null to json.optString("detail", "Lỗi kết nối mã $code")
            } catch (e: Exception) {
                null to "Không thể kết nối Server: ${e.message ?: "lỗi mạng"}"
            }
        }

    private suspend fun getJson(urlStr: String): Pair<JSONObject?, String> =
        withContext(Dispatchers.IO) {
            try {
                val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 8000
                    readTimeout = 8000
                    setRequestProperty("ngrok-skip-browser-warning", "true")
                }
                val code = conn.responseCode
                val stream = if (code in 200..299) conn.inputStream else conn.errorStream
                val text = stream?.bufferedReader()?.readText() ?: ""
                val json = if (text.isNotEmpty()) JSONObject(text) else JSONObject()
                if (code in 200..299) json to ""
                else null to json.optString("detail", "Lỗi kết nối mã $code")
            } catch (e: Exception) {
                null to "Không thể kết nối Server: ${e.message ?: "lỗi mạng"}"
            }
        }

    private fun parseUser(u: JSONObject): UserProfile {
        val uname = u.optString("username")
        val disp = u.optString("display_name").ifBlank { uname }
        return UserProfile(
            username = uname,
            displayName = disp,
            avatarB64 = u.optString("avatar_b64", ""),
            bio = u.optString("bio", ""),
            elo = u.optInt("elo", 1200),
            wins = u.optInt("wins", 0),
            losses = u.optInt("losses", 0),
            draws = u.optInt("draws", 0),
            role = u.optString("role", "player"),
            isBanned = u.optInt("is_banned", 0) == 1 || u.optBoolean("is_banned", false)
        )
    }

    suspend fun register(
        serverUrl: String,
        username: String,
        password: String,
        displayName: String = ""
    ): Pair<UserProfile?, String> {
        val base = serverUrl.trim().trimEnd('/')
        val (res, err) = postJson(
            "$base/api/register",
            JSONObject()
                .put("username", username)
                .put("password", password)
                .put("display_name", displayName)
        )
        val u = res?.optJSONObject("user") ?: return null to err
        return parseUser(u) to ""
    }

    suspend fun login(serverUrl: String, username: String, password: String): Pair<UserProfile?, String> {
        val base = serverUrl.trim().trimEnd('/')
        val (res, err) = postJson(
            "$base/api/login",
            JSONObject().put("username", username).put("password", password)
        )
        val u = res?.optJSONObject("user") ?: return null to err
        return parseUser(u) to ""
    }

    suspend fun fetchProfile(serverUrl: String, username: String): Triple<UserProfile?, List<GameRecord>, String> {
        val base = serverUrl.trim().trimEnd('/')
        val encoded = URLEncoder.encode(username.trim(), "UTF-8")
        val (res, err) = getJson("$base/api/profile/$encoded")
        if (res == null) return Triple(null, emptyList(), err)
        val u = res.optJSONObject("user")?.let(::parseUser)
        val arr = res.optJSONArray("games")
        val list = mutableListOf<GameRecord>()
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val g = arr.getJSONObject(i)
                list.add(
                    GameRecord(
                        whitePlayer = g.optString("white_player"),
                        blackPlayer = g.optString("black_player"),
                        winner = g.optString("winner"),
                        termination = g.optString("termination"),
                        mode = g.optString("mode"),
                        createdAt = g.optString("created_at")
                    )
                )
            }
        }
        return Triple(u, list, "")
    }

    suspend fun updateProfile(
        serverUrl: String,
        username: String,
        displayName: String,
        bio: String,
        avatarB64: String? = null
    ): Pair<UserProfile?, String> {
        val base = serverUrl.trim().trimEnd('/')
        val encoded = URLEncoder.encode(username.trim(), "UTF-8")
        val body = JSONObject()
            .put("display_name", displayName)
            .put("bio", bio)
        if (avatarB64 != null) {
            body.put("avatar_b64", avatarB64)
        }
        val (res, err) = postJson("$base/api/profile/$encoded", body)
        val u = res?.optJSONObject("user") ?: return null to err
        return parseUser(u) to ""
    }

    suspend fun fetchPlayers(
        serverUrl: String,
        page: Int = 1,
        pageSize: Int = 50,
        search: String = "",
        sort: String = "elo"
    ): Pair<PlayersPage?, String> {
        val base = serverUrl.trim().trimEnd('/')
        val qSearch = URLEncoder.encode(search.trim(), "UTF-8")
        val qSort = URLEncoder.encode(sort.trim(), "UTF-8")
        val (res, err) = getJson("$base/api/players?page=$page&page_size=$pageSize&search=$qSearch&sort=$qSort")
        if (res == null) return null to err
        val arr = res.optJSONArray("players")
        val list = mutableListOf<UserProfile>()
        if (arr != null) {
            for (i in 0 until arr.length()) {
                list.add(parseUser(arr.getJSONObject(i)))
            }
        }
        return PlayersPage(
            players = list,
            total = res.optInt("total", list.size),
            page = res.optInt("page", page),
            totalPages = res.optInt("total_pages", 1)
        ) to ""
    }

    suspend fun saveGame(
        serverUrl: String,
        whitePlayer: String,
        blackPlayer: String,
        winner: String,
        termination: String,
        mode: String,
        pgn: String
    ) {
        val base = serverUrl.trim().trimEnd('/')
        if (base.isEmpty()) return
        postJson(
            "$base/api/games",
            JSONObject()
                .put("white_player", whitePlayer)
                .put("black_player", blackPlayer)
                .put("winner", winner)
                .put("termination", termination)
                .put("mode", mode)
                .put("pgn", pgn)
        )
    }
}
