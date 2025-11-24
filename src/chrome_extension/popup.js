document.addEventListener('DOMContentLoaded', async () => {
    const urlInput = document.getElementById('youtubeUrl');
    const dirInput = document.getElementById('outputDir');
    const sendBtn = document.getElementById('sendBtn');
    const statusDiv = document.getElementById('status');
    const queueDisplay = document.getElementById('queueDisplay');

    // 1. Load saved directory from storage
    chrome.storage.local.get(['outputDirectory'], (result) => {
        if (result.outputDirectory) {
            dirInput.value = result.outputDirectory;
        }
    });

    // 2. Get current tab URL
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab && tab.url) {
        urlInput.value = tab.url;
    }

    // 3. Request current queue status from background
    chrome.runtime.sendMessage({ action: "getQueueStatus" }, (response) => {
        if (response && response.queueLength !== undefined) {
            queueDisplay.textContent = `Queue: ${response.queueLength} | Active: ${response.isProcessing ? 'Yes' : 'No'}`;
        }
    });

    // 4. Handle Button Click
    sendBtn.addEventListener('click', () => {
        const url = urlInput.value;
        const dir = dirInput.value;

        if (!url || !dir) {
            statusDiv.textContent = "URL and Directory are required.";
            statusDiv.style.color = "#ff4444";
            return;
        }

        // Save directory for next time
        chrome.storage.local.set({ outputDirectory: dir });

        // Send to background script to handle queuing
        chrome.runtime.sendMessage({
            action: "enqueue",
            payload: {
                youtube_url: url,
                output_directory: dir
            }
        }, (response) => {
            if (response.status === "queued") {
                statusDiv.textContent = "Added to queue!";
                statusDiv.style.color = "#00ff00";
                // Update queue display
                queueDisplay.textContent = `Queue: ${response.queueLength} | Active: Yes`;
                
                // Clear status after 2 seconds
                setTimeout(() => { statusDiv.textContent = ""; }, 2000);
            }
        });
    });
});