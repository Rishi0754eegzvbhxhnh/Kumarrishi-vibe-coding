import os
import shutil
import sys

def organize_files(target_dir=None):
    if target_dir is None:
        # Default to the directory where this script is located
        target_dir = os.path.dirname(os.path.abspath(__file__))
    
    print(f"Organizing files in: {target_dir}")
    
    # Define source folders
    images_dir = os.path.join(target_dir, "Images")
    docs_dir = os.path.join(target_dir, "Documents")
    videos_dir = os.path.join(target_dir, "Videos")
    
    # Ensure destination directories exist
    os.makedirs(images_dir, exist_ok=True)
    os.makedirs(docs_dir, exist_ok=True)
    os.makedirs(videos_dir, exist_ok=True)
    
    # Extension mappings
    image_extensions = ('.jpg', '.jpeg', '.gif')
    doc_extensions = ('.txt',)
    video_extensions = ('.mp4',)
    
    moved_count = {
        "Images": 0,
        "Documents": 0,
        "Videos": 0
    }
    
    try:
        # List files in the target directory
        for item in os.listdir(target_dir):
            item_path = os.path.join(target_dir, item)
            
            # Skip directories, only process files
            if os.path.isdir(item_path):
                continue
                
            # Skip this script itself
            if item == os.path.basename(__file__):
                continue
                
            filename_lower = item.lower()
            dest_dir = None
            category = None
            
            if filename_lower.endswith(image_extensions):
                dest_dir = images_dir
                category = "Images"
            elif filename_lower.endswith(doc_extensions):
                dest_dir = docs_dir
                category = "Documents"
            elif filename_lower.endswith(video_extensions):
                dest_dir = videos_dir
                category = "Videos"
                
            if dest_dir:
                dest_path = os.path.join(dest_dir, item)
                print(f"Moving: {item} -> {category}/")
                shutil.move(item_path, dest_path)
                moved_count[category] += 1
                
        print("\nOrganization complete!")
        print(f"Moved to Images: {moved_count['Images']} file(s)")
        print(f"Moved to Documents: {moved_count['Documents']} file(s)")
        print(f"Moved to Videos: {moved_count['Videos']} file(s)")
        
    except Exception as e:
        print(f"An error occurred: {e}", file=sys.stderr)

if __name__ == "__main__":
    # If a path is provided as an argument, use it; otherwise use current directory
    path = sys.argv[1] if len(sys.argv) > 1 else None
    organize_files(path)
