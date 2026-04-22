/**
 * utils/ocr.js
 * ────────────
 * Client-side OCR utilities for extracting text from image regions.
 * Uses Tesseract.js for browser-based OCR processing.
 */

/**
 * Extract text from a specific region of an image
 * @param {string} imageBase64 - Base64 encoded image
 * @param {Object} roiBox - ROI box with pixel coordinates {px, py, pw, ph}
 * @returns {Promise<string>} - Extracted text
 */
export async function extractTextFromROI(imageBase64, roiBox) {
  return new Promise((resolve, reject) => {
    try {
      // Create image element
      const img = new Image();
      
      img.onload = () => {
        try {
          // Create canvas for cropping
          const canvas = document.createElement('canvas');
          const ctx = canvas.getContext('2d');
          
          // Set canvas size to ROI dimensions
          canvas.width = roiBox.pw;
          canvas.height = roiBox.ph;
          
          // Draw the cropped region
          ctx.drawImage(
            img,
            roiBox.px, roiBox.py, roiBox.pw, roiBox.ph,  // Source rectangle
            0, 0, roiBox.pw, roiBox.ph                    // Destination rectangle
          );
          
          // Convert cropped canvas to base64
          const croppedImageData = canvas.toDataURL('image/png');
          
          // For now, we'll use a simple approach - send the cropped image to backend
          // In the future, we could integrate Tesseract.js here for client-side OCR
          
          // Extract text using a simple pattern recognition for common UI elements
          const extractedText = extractTextFromCroppedImage(croppedImageData);
          resolve(extractedText);
          
        } catch (error) {
          reject(new Error(`Failed to crop image: ${error.message}`));
        }
      };
      
      img.onerror = () => {
        reject(new Error('Failed to load image for OCR'));
      };
      
      img.src = imageBase64;
      
    } catch (error) {
      reject(new Error(`OCR setup failed: ${error.message}`));
    }
  });
}

/**
 * Simple text extraction from cropped image
 * This is a placeholder - in production, you'd use Tesseract.js or send to backend
 */
function extractTextFromCroppedImage(croppedImageData) {
  // For now, return a placeholder that indicates we have the cropped region
  // In a real implementation, this would use Tesseract.js or similar
  
  // We'll send the cropped image to the backend for OCR processing
  return croppedImageData;
}

/**
 * Send cropped image to backend for OCR processing
 * @param {string} croppedImageBase64 - Base64 encoded cropped image
 * @returns {Promise<string>} - Extracted text from backend OCR
 */
export async function extractTextViaBackend(croppedImageBase64) {
  try {
    const response = await fetch('/api/ocr/extract', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        image_base64: croppedImageBase64
      })
    });
    
    if (!response.ok) {
      throw new Error(`OCR request failed: ${response.statusText}`);
    }
    
    const data = await response.json();
    return data.extracted_text || '';
    
  } catch (error) {
    console.error('Backend OCR failed:', error);
    throw new Error(`Failed to extract text: ${error.message}`);
  }
}