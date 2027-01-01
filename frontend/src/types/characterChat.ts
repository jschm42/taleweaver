import type { SkinId } from '@/skins/skinRegistry'

export interface CharacterChatMember {
  key: string
  character_id: string
  name: string
  persona: string
  profile_image: string | null
  voice: string | null
  deleted: boolean
}

export interface CharacterChat {
  id: string
  title: string
  situation: string
  ui_skin: SkinId
  members: CharacterChatMember[]
  player_character_id: string | null
  last_activity_at: string | null
  created_at: string | null
}

export interface CharacterChatMessage {
  id: string
  chat_id: string
  sender: 'user' | 'character'
  speaker_id: string | null
  speaker_name: string
  text: string
  created_at: string | null
}

export interface CharacterChatDetailResponse {
  chat: CharacterChat
  messages: CharacterChatMessage[]
  has_more: boolean
}

export interface CreateCharacterChatRequest {
  character_ids: string[]
  ui_skin?: SkinId
  situation?: string
  title?: string
  player_character_id?: string | null
}

export interface UpdateCharacterChatRequest {
  title?: string
  situation?: string
  ui_skin?: SkinId
  character_ids?: string[]
  player_character_id?: string | null
}

export interface ChatStreamHandlers {
  onUserMessage?: (message: CharacterChatMessage) => void
  onReplyStart?: (payload: { turn_index: number; speaker_id: string; speaker_name: string }) => void
  onReplyDelta?: (payload: { turn_index: number; delta: string }) => void
  onReplyEnd?: (payload: { turn_index: number }) => void
  onDone?: (messages: CharacterChatMessage[]) => void
  onError?: (detail: string) => void
}
