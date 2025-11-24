// This script runs in the background and handles the queue.
// Even if the popup closes, this keeps running.

let downloadQueue = [];
let isProcessing = false;

// Listen for messages from popup
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    
    if (request.action === "enqueue") {
        downloadQueue.push(request.payload);
        console.log("Item added to queue. Queue length:", downloadQueue.length);
        
        // Start processing if not already running
        processQueue();
        
        sendResponse({ 
            status: "queued", 
            queueLength: downloadQueue.length + (isProcessing ? 1 : 0) 
        });
    }
    
    else if (request.action === "getQueueStatus") {
        sendResponse({ 
            queueLength: downloadQueue.length, 
            isProcessing: isProcessing 
        });
    }
    
    return true; // Indicates async response
});

async function processQueue() {
    if (isProcessing) return; // Already working
    if (downloadQueue.length === 0) return; // Nothing to do

    isProcessing = true;
    const currentTask = downloadQueue.shift(); // Get next item

    console.log("Processing:", currentTask.youtube_url);

    try {
        const response = await fetch("http://127.0.0.1:8000/process_video", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(currentTask)
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Server error: ${response.status} - ${errorText}`);
        }

        const data = await response.json();
        
        // Notify user of success
        chrome.notifications.create({
            type: "basic",
            iconUrl: "icons/icon48.png", // Ensure you have an icon, or this might fail silently
            title: "Download Complete",
            message: `Saved to: ${currentTask.output_directory}`
        });

    } catch (error) {
        console.error("Download failed:", error);
        
        chrome.notifications.create({
            type: "basic",
            iconUrl: "icons/icon48.png",
            title: "Download Failed",
            message: error.message
        });
    } finally {
        isProcessing = false;
        // Recursive call to handle next item in queue
        processQueue();
    }
}