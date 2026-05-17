import { MapContainer, TileLayer, Polyline } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import { Calendar, Clock, Navigation, Activity as ActivityIcon, ChevronLeft, ChevronRight } from 'lucide-react';
import type { Activity } from '../App';
import { decodePolyline, getBounds, getCenter } from '../utils/polyline';
import { useEffect, useState } from 'react';

// Fix for default marker icon in Leaflet with Webpack/Vite
import L from 'leaflet';
import icon from 'leaflet/dist/images/marker-icon.png';
import iconShadow from 'leaflet/dist/images/marker-shadow.png';

let DefaultIcon = L.icon({
    iconUrl: icon,
    shadowUrl: iconShadow,
    iconSize: [25, 41],
    iconAnchor: [12, 41]
});
L.Marker.prototype.options.icon = DefaultIcon;

// Photo Carousel Component
function PhotoCarousel({ photos }: { photos: string[] }) {
    const [currentIndex, setCurrentIndex] = useState(0);

    const nextPhoto = () => {
        setCurrentIndex((prev) => (prev + 1) % photos.length);
    };

    const prevPhoto = () => {
        setCurrentIndex((prev) => (prev - 1 + photos.length) % photos.length);
    };

    return (
        <div className="relative w-full h-64 bg-slate-800 rounded-lg overflow-hidden">
            <img
                src={photos[currentIndex]}
                alt={`Activity photo ${currentIndex + 1}`}
                className="w-full h-full object-contain"
            />

            {/* Navigation Arrows */}
            {photos.length > 1 && (
                <>
                    <button
                        onClick={prevPhoto}
                        className="absolute left-2 top-1/2 -translate-y-1/2 bg-slate-900/70 hover:bg-slate-900/90 text-white p-2 rounded-full transition-colors z-10"
                        aria-label="Previous photo"
                    >
                        <ChevronLeft size={20} />
                    </button>
                    <button
                        onClick={nextPhoto}
                        className="absolute right-2 top-1/2 -translate-y-1/2 bg-slate-900/70 hover:bg-slate-900/90 text-white p-2 rounded-full transition-colors z-10"
                        aria-label="Next photo"
                    >
                        <ChevronRight size={20} />
                    </button>

                    {/* Photo Counter */}
                    <div className="absolute bottom-2 right-2 bg-slate-900/70 text-white px-2 py-1 rounded text-xs z-10">
                        {currentIndex + 1} / {photos.length}
                    </div>
                </>
            )}

            <div className="absolute inset-0 bg-gradient-to-t from-slate-900/50 to-transparent pointer-events-none"></div>
        </div>
    );
}

interface ActivitySidebarProps {
    activity: Activity | null;
}

export function ActivitySidebar({ activity }: ActivitySidebarProps) {
    const [mapKey, setMapKey] = useState(0); // Force map re-render on activity change

    useEffect(() => {
        if (activity) {
            setMapKey(prev => prev + 1);
        }
    }, [activity]);

    if (!activity) {
        return (
            <div className="h-full flex items-center justify-center bg-slate-800 rounded-xl border border-slate-700 overflow-hidden shadow-lg">
                <p className="text-slate-400 text-center p-8">
                    Ask about your activities to see details here!
                </p>
            </div>
        );
    }

    // Decode the polyline
    const decodedPolyline = activity.polyline ? decodePolyline(activity.polyline) : [];
    const center = decodedPolyline.length > 0 ? getCenter(decodedPolyline) : [48.8566, 2.32];
    const bounds = decodedPolyline.length > 0 ? getBounds(decodedPolyline) : null;

    return (
        <div className="h-full flex flex-col bg-slate-800 rounded-xl border border-slate-700 overflow-hidden shadow-lg">
            {/* Header */}
            <div className="p-4 border-b border-slate-700 bg-slate-800">
                <h2 className="text-lg font-semibold text-primary truncate">{activity.name}</h2>
            </div>

            {/* Photo Area - Carousel */}
            {activity.photos && activity.photos.length > 0 && (
                <div className="min-h-64 relative overflow-hidden bg-slate-900 border-b border-slate-700">
                    {activity.photos.length > 1 ? (
                        // Multiple photos - show carousel
                        <PhotoCarousel photos={activity.photos} />
                    ) : (
                        // Single photo
                        <>
                            <img
                                src={activity.photos[0]}
                                alt={activity.name}
                                className="w-full h-64 object-contain bg-slate-800"
                            />
                            <div className="absolute inset-0 bg-gradient-to-t from-slate-900/50 to-transparent pointer-events-none"></div>
                        </>
                    )}
                </div>
            )}

            {/* Map Area */}
            {decodedPolyline.length > 0 && (
                <div className="h-48 relative bg-slate-900 z-0">
                    <MapContainer
                        key={mapKey}
                        center={center as [number, number]}
                        bounds={bounds!}
                        style={{ height: '100%', width: '100%' }}
                        zoomControl={false}
                        attributionControl={false}
                    >
                        <TileLayer
                            url="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"
                        />
                        <Polyline
                            positions={decodedPolyline}
                            pathOptions={{ color: '#ec4899', weight: 4, opacity: 0.8 }}
                        />
                    </MapContainer>

                    {/* Map Overlay Gradient */}
                    <div className="absolute inset-0 pointer-events-none shadow-inner z-[400]" style={{ boxShadow: 'inset 0 0 20px rgba(15, 23, 42, 0.5)' }}></div>
                </div>
            )}

            {/* Stats Grid */}
            <div className="flex-1 p-4 overflow-y-auto">
                <div className="grid grid-cols-1 gap-4">
                    {/* Stat Item */}
                    <div className="bg-slate-900/50 p-3 rounded-lg border border-slate-700/50 flex items-center justify-between">
                        <div className="flex items-center gap-3">
                            <div className="p-2 rounded-md bg-slate-800 text-primary">
                                <ActivityIcon size={18} />
                            </div>
                            <span className="text-sm text-slate-400">Type</span>
                        </div>
                        <span className="font-medium text-slate-200">{activity.type}</span>
                    </div>

                    <div className="bg-slate-900/50 p-3 rounded-lg border border-slate-700/50 flex items-center justify-between">
                        <div className="flex items-center gap-3">
                            <div className="p-2 rounded-md bg-slate-800 text-primary">
                                <Calendar size={18} />
                            </div>
                            <span className="text-sm text-slate-400">Date</span>
                        </div>
                        <span className="font-medium text-slate-200">{new Date(activity.start_date).toLocaleDateString()}</span>
                    </div>

                    <div className="bg-slate-900/50 p-3 rounded-lg border border-slate-700/50 flex items-center justify-between">
                        <div className="flex items-center gap-3">
                            <div className="p-2 rounded-md bg-slate-800 text-primary">
                                <Navigation size={18} />
                            </div>
                            <span className="text-sm text-slate-400">Distance</span>
                        </div>
                        <span className="font-medium text-slate-200">{activity.distance.toFixed(2)} km</span>
                    </div>

                    <div className="bg-slate-900/50 p-3 rounded-lg border border-slate-700/50 flex items-center justify-between">
                        <div className="flex items-center gap-3">
                            <div className="p-2 rounded-md bg-slate-800 text-primary">
                                <Clock size={18} />
                            </div>
                            <span className="text-sm text-slate-400">Time</span>
                        </div>
                        <span className="font-medium text-slate-200">{Math.round(activity.moving_time)} min</span>
                    </div>
                </div>
            </div>
        </div>
    );
}
