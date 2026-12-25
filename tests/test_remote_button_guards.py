def _writes(aioclient_mock):
    return [
        call for call in aioclient_mock.mock_calls if call[1].path == "/http-write.json"
    ]
